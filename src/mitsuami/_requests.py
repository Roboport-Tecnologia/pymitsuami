"""Requests: alerts, file dialogs, the clipboard, launching, the trash,
notifications, captures. Each is one question, answered once by an event
(mitsuami-ffi's DESIGN.md §7); here a `Request`, done when its answer
comes."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, cast

from mitsuami.raw import ffi, lib

from ._core import APP, NodeCore, path_bytes, utf8, verify_access
from ._enums import AlertStyle, LaunchTarget, RequestOutcome
from ._errors import check

type CData = Any


class RequestCancelledError(Exception):
    """The app cancelled the request (`Request.cancel`), or the app ended
    before it was answered."""


class RequestError(Exception):
    """The platform couldn't do what was asked: `outcome` is
    `RequestOutcome.FAILED` (with the platform's `message`) or
    `UNAVAILABLE` (it has no such service)."""

    def __init__(self, outcome: RequestOutcome, message: str) -> None:
        super().__init__(message or outcome.name)
        self.outcome = outcome
        self.message = message


_PENDING: Final = object()


class Request[T]:
    """A request waiting for its answer, which always comes, once. Its
    callbacks run on the app's thread when it does."""

    def __init__(
        self, convert: Callable[[RequestOutcome, tuple[object, ...]], T]
    ) -> None:
        self._convert = convert
        self._handle: CData = ffi.NULL
        self._user_data: CData = APP.keep(self)
        self._value: object = _PENDING
        self._error: BaseException | None = None
        self._callbacks: list[Callable[[Request[T]], object]] = []
        self._cancelling = False

    def _start(self, call: Callable[[CData, CData], int], function: str) -> Request[T]:
        """Makes the call with this request's userData and handle output."""
        handle = ffi.new("MimiRequest *")
        try:
            check(call(self._user_data, handle), function)
        except BaseException:
            APP.release(self._user_data)
            raise
        self._handle = handle[0]
        return self

    def done(self) -> bool:
        """Whether its answer came."""
        return self._value is not _PENDING or self._error is not None

    def result(self) -> T:
        """What it answered, or the exception it ended with. RuntimeError
        while it waits: wait with `add_done_callback`."""
        if self._error is not None:
            raise self._error
        if self._value is _PENDING:
            raise RuntimeError("the request hasn't been answered yet")
        return cast("T", self._value)

    def exception(self) -> BaseException | None:
        if not self.done():
            raise RuntimeError("the request hasn't been answered yet")
        return self._error

    def add_done_callback(self, callback: Callable[[Request[T]], object]) -> None:
        """Calls `callback` with this request when its answer comes, or now if
        it has."""
        if self.done():
            callback(self)
        else:
            self._callbacks.append(callback)

    def then(self, callback: Callable[[T], object]) -> Request[T]:
        """Calls `callback` with its value when it's answered, unless it ends
        with an exception, which then goes where a handler's would."""
        self.add_done_callback(lambda request: callback(request.result()))
        return self

    def __await__(self) -> Generator[Any, None, T]:
        """Waits for its answer in a task on the app's loop. Cancelling the
        task cancels the request."""
        future = cast("asyncio.Future[T]", asyncio.get_running_loop().create_future())

        def answered(request: Request[T]) -> None:
            if future.done():
                return
            if request._error is not None:
                future.set_exception(request._error)
            else:
                future.set_result(cast("T", request._value))

        def cancelled(future: asyncio.Future[T]) -> None:
            if future.cancelled() and not self.done():
                self.cancel()

        self.add_done_callback(answered)
        future.add_done_callback(cancelled)
        return (yield from future.__await__())

    def cancel(self) -> bool:
        """Takes down what it shows (an alert, a dialog) or stops waiting
        (the clipboard): it then ends with RequestCancelledError. False if it was
        answered already."""
        if self.done():
            return False
        if not self._cancelling:
            self._cancelling = True
            check(lib.mimiCancelRequest(self._handle), "mimiCancelRequest")
        return True

    def _answer(self, outcome: int, values: tuple[object, ...]) -> None:
        result = RequestOutcome(outcome)
        try:
            if result == RequestOutcome.CANCELLED and self._cancelling:
                raise RequestCancelledError
            self._value = self._convert(result, values)
        except BaseException as error:
            self._error = error
        callbacks, self._callbacks = self._callbacks, []
        for callback in callbacks:
            callback(self)


def _done(outcome: RequestOutcome, values: tuple[object, ...]) -> None:
    """A request that answers only how it went (REQUEST_FINISHED)."""
    if outcome == RequestOutcome.COMPLETED:
        return
    message = values[1] if len(values) > 1 else ""
    if outcome == RequestOutcome.CANCELLED:
        raise RequestCancelledError(message)
    raise RequestError(outcome, str(message))


def _failed(outcome: RequestOutcome, values: tuple[object, ...]) -> RequestError:
    return RequestError(outcome, "")


def _window(window: NodeCore | None) -> CData:
    return ffi.NULL if window is None else window.handle


class _Strings:
    """C strings that stay referenced until the call returns."""

    def __init__(self) -> None:
        self.keep: list[object] = []

    def text(self, value: str | None) -> CData:
        if value is None:
            return ffi.NULL
        c = ffi.new("char[]", utf8(value))
        self.keep.append(c)
        return c

    def path(self, value: str | os.PathLike[str] | None) -> CData:
        if value is None:
            return ffi.NULL
        c = ffi.new("char[]", path_bytes(value))
        self.keep.append(c)
        return c

    def array(self, values: Sequence[CData]) -> CData:
        c = ffi.new("const char *[]", list(values))
        self.keep.append(c)
        return c


# ── Alerts ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AlertButton:
    title: str
    destructive: bool = False
    """It destroys something (Delete): drawn so where the platform's alerts
    draw one. At most one button is."""


def show_alert(
    title: str,
    message: str = "",
    buttons: Sequence[str | AlertButton] = (),
    *,
    style: AlertStyle = AlertStyle.INFO,
    window: NodeCore | None = None,
) -> Request[int | None]:
    """Shows an alert on `window` (or the focused one). Its value is the
    index of the button chosen, in order of importance, the first the
    default (none: the platform's OK); None if the user dismissed it."""
    instance = verify_access()
    strings = _Strings()
    items = [AlertButton(b) if isinstance(b, str) else b for b in buttons]
    buttons_c = ffi.new(
        "MimiAlertButton[]",
        [
            {
                "type": lib.MIMI_TYPE_ALERT_BUTTON,
                "title": strings.text(b.title),
                "destructive": b.destructive,
            }
            for b in items
        ],
    )

    def convert(outcome: RequestOutcome, values: tuple[object, ...]) -> int | None:
        if outcome == RequestOutcome.COMPLETED:
            index = values[0]
            assert isinstance(index, int)
            return index
        if outcome == RequestOutcome.CANCELLED:
            return None
        raise _failed(outcome, values)

    request: Request[int | None] = Request(convert)

    def call(user_data: CData, handle: CData) -> int:
        info = ffi.new(
            "MimiAlertInfo *",
            {
                "type": lib.MIMI_TYPE_ALERT_INFO,
                "window": _window(window),
                "userData": user_data,
                "title": strings.text(title),
                "message": strings.text(message),
                "style": int(style),
                "buttonCount": len(items),
                "buttons": buttons_c if items else ffi.NULL,
            },
        )
        return int(lib.mimiShowAlert(instance, info, handle))

    return request._start(call, "mimiShowAlert")


# ── File dialogs ────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class FileFilter:
    """A kind of file a dialog offers: its name, and its extensions without
    the dot."""

    name: str
    extensions: Sequence[str]


def _filters(strings: _Strings, filters: Sequence[FileFilter]) -> CData:
    if not filters:
        return ffi.NULL
    return ffi.new(
        "MimiFileFilter[]",
        [
            {
                "type": lib.MIMI_TYPE_FILE_FILTER,
                "name": strings.text(f.name),
                "extensionCount": len(f.extensions),
                "extensions": strings.array([strings.text(e) for e in f.extensions]),
            }
            for f in filters
        ],
    )


def _paths(
    outcome: RequestOutcome, values: tuple[object, ...]
) -> tuple[Path, ...] | None:
    if outcome == RequestOutcome.COMPLETED:
        paths = values[0]
        assert isinstance(paths, tuple)
        return tuple(Path(p) for p in paths)
    if outcome == RequestOutcome.CANCELLED:
        return None
    raise _failed(outcome, values)


def open_files(
    title: str = "",
    *,
    filters: Sequence[FileFilter] = (),
    start_folder: str | os.PathLike[str] | None = None,
    multiple: bool = False,
    folders: bool = False,
    window: NodeCore | None = None,
) -> Request[tuple[Path, ...] | None]:
    """Asks the user for files (or folders) to open. Its value is their
    paths; None if the user cancelled."""
    instance = verify_access()
    strings = _Strings()
    filters_c = _filters(strings, filters)
    flags = (lib.MIMI_OPEN_FILE_DIALOG_MULTIPLE_BIT if multiple else 0) | (
        lib.MIMI_OPEN_FILE_DIALOG_FOLDERS_BIT if folders else 0
    )
    request: Request[tuple[Path, ...] | None] = Request(_paths)

    def call(user_data: CData, handle: CData) -> int:
        info = ffi.new(
            "MimiOpenFileDialogInfo *",
            {
                "type": lib.MIMI_TYPE_OPEN_FILE_DIALOG_INFO,
                "window": _window(window),
                "userData": user_data,
                "flags": flags,
                "title": strings.text(title),
                "startFolder": strings.path(start_folder),
                "filterCount": len(filters),
                "filters": filters_c,
            },
        )
        return int(lib.mimiShowOpenFileDialog(instance, info, handle))

    return request._start(call, "mimiShowOpenFileDialog")


def save_file(
    title: str = "",
    *,
    name: str = "",
    filters: Sequence[FileFilter] = (),
    start_folder: str | os.PathLike[str] | None = None,
    window: NodeCore | None = None,
) -> Request[Path | None]:
    """Asks the user where to save, suggesting `name`. Its value is the
    path; None if the user cancelled."""
    instance = verify_access()
    strings = _Strings()
    filters_c = _filters(strings, filters)

    def convert(outcome: RequestOutcome, values: tuple[object, ...]) -> Path | None:
        paths = _paths(outcome, values)
        return None if paths is None or len(paths) == 0 else paths[0]

    request: Request[Path | None] = Request(convert)

    def call(user_data: CData, handle: CData) -> int:
        info = ffi.new(
            "MimiSaveFileDialogInfo *",
            {
                "type": lib.MIMI_TYPE_SAVE_FILE_DIALOG_INFO,
                "window": _window(window),
                "userData": user_data,
                "title": strings.text(title),
                "name": strings.text(name),
                "startFolder": strings.path(start_folder),
                "filterCount": len(filters),
                "filters": filters_c,
            },
        )
        return int(lib.mimiShowSaveFileDialog(instance, info, handle))

    return request._start(call, "mimiShowSaveFileDialog")


# ── The clipboard ───────────────────────────────────────────────────────────


def get_clipboard_text() -> Request[str]:
    """The clipboard's text: empty if it holds none."""
    instance = verify_access()

    def convert(outcome: RequestOutcome, values: tuple[object, ...]) -> str:
        if outcome != RequestOutcome.COMPLETED:
            raise _failed(outcome, values)
        text = values[0]
        assert isinstance(text, str)
        return text

    request: Request[str] = Request(convert)
    return request._start(
        lambda user_data, handle: int(
            lib.mimiRequestClipboardText(instance, user_data, handle)
        ),
        "mimiRequestClipboardText",
    )


def set_clipboard_text(text: str) -> Request[None]:
    """Puts text on the clipboard; RequestError if it couldn't, with why."""
    instance = verify_access()
    data = utf8(text)
    request: Request[None] = Request(_done)
    return request._start(
        lambda user_data, handle: int(
            lib.mimiSetClipboardText(instance, data, user_data, handle)
        ),
        "mimiSetClipboardText",
    )


# ── Launching, the trash, notifications ─────────────────────────────────────


def launch(
    target: str | os.PathLike[str], *, window: NodeCore | None = None
) -> Request[None]:
    """Opens a URL (a string with a scheme) in its app, or a file or folder
    (a path) in the app the platform picks for it."""
    instance = verify_access()
    strings = _Strings()
    is_url = isinstance(target, str) and "://" in target
    request: Request[None] = Request(_done)

    def call(user_data: CData, handle: CData) -> int:
        info = ffi.new(
            "MimiLaunchInfo *",
            {
                "type": lib.MIMI_TYPE_LAUNCH_INFO,
                "window": _window(window),
                "userData": user_data,
                "targetType": int(LaunchTarget.URL if is_url else LaunchTarget.PATH),
                "target": strings.text(str(target)) if is_url else strings.path(target),
            },
        )
        return int(lib.mimiLaunch(instance, info, handle))

    return request._start(call, "mimiLaunch")


def move_to_trash(
    paths: Sequence[str | os.PathLike[str]], *, window: NodeCore | None = None
) -> Request[None]:
    """Moves files and folders to the trash."""
    instance = verify_access()
    strings = _Strings()
    paths_c = strings.array([strings.path(p) for p in paths])
    request: Request[None] = Request(_done)

    def call(user_data: CData, handle: CData) -> int:
        info = ffi.new(
            "MimiTrashInfo *",
            {
                "type": lib.MIMI_TYPE_TRASH_INFO,
                "window": _window(window),
                "userData": user_data,
                "pathCount": len(paths),
                "paths": paths_c,
            },
        )
        return int(lib.mimiMoveToTrash(instance, info, handle))

    return request._start(call, "mimiMoveToTrash")


def show_notification(
    title: str, body: str = "", *, id: str | None = None
) -> Request[None]:
    """Shows a notification; another with the same `id` replaces it."""
    instance = verify_access()
    strings = _Strings()
    request: Request[None] = Request(_done)

    def call(user_data: CData, handle: CData) -> int:
        info = ffi.new(
            "MimiNotificationInfo *",
            {
                "type": lib.MIMI_TYPE_NOTIFICATION_INFO,
                "userData": user_data,
                "id": strings.text(id),
                "title": strings.text(title),
                "body": strings.text(body),
            },
        )
        return int(lib.mimiShowNotification(instance, info, handle))

    return request._start(call, "mimiShowNotification")


def capture(window: NodeCore, path: str | os.PathLike[str]) -> Request[None]:
    """Captures a window's content as the platform draws it, offscreen, to
    a PNG at `path`, for tests and tools."""
    data = path_bytes(path)
    request: Request[None] = Request(_done)
    return request._start(
        lambda user_data, handle: int(
            lib.mimiCaptureWindow(window.handle, data, user_data, handle)
        ),
        "mimiCaptureWindow",
    )
