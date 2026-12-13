"""The app: one per process. `run` gives it the thread until its last
window closes, and every event reaches Python through one callback."""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from typing import Any

from mitsuami import raw
from mitsuami.raw import ffi, lib

from ._core import APP, NodeCore, key, on_ui_thread, read_utf8, running, verify_access
from ._enums import DebugMessageSeverityFlags, InstanceCreateFlags, Result
from ._errors import DebugMessage, check, remember
from ._signal import Signal

type CData = Any

messages: Signal[[DebugMessage]] = Signal()
"""The library's warnings, and its errors at the severities asked for
(errors also raise MitsuamiError from the call). Called on the thread the
call was made on; a handler must not call mitsuami. Without a handler
they're written to standard error."""


class _Run:
    """What one run of the app keeps."""

    def __init__(self, ready: Callable[[], object]) -> None:
        self.ready: Callable[[], object] | None = ready
        self.error: BaseException | None = None
        # What userData points to while the library holds it: posted
        # functions and timers, by the address cffi's handle has.
        self.handles: dict[int, CData] = {}


_run: _Run | None = None


def run(
    id: str,
    name: str,
    ready: Callable[[], object],
    *,
    extensions: Sequence[str] = (),
    flags: InstanceCreateFlags = InstanceCreateFlags.NONE,
    icon_name: str | None = None,
    icon_file: str | None = None,
    message_severities: DebugMessageSeverityFlags = (
        DebugMessageSeverityFlags.WARNING | DebugMessageSeverityFlags.ERROR
    ),
) -> None:
    """Runs the app on this thread (the main thread, as macOS needs) until
    its last window closes or `exit()`. `ready` is called once the platform
    has started: make the windows there.

    An exception a handler raises ends the app, and `run` raises it again.
    `extensions` are enabled by name (`MIMI_ROP_extras`): starting fails if
    the library lacks one."""
    global _run
    if running():
        raise RuntimeError("The app is already running: there's one per process.")
    keep: list[object] = []

    def string(text: str | None) -> object:
        if text is None:
            return ffi.NULL
        c = ffi.new("char[]", text.encode())
        keep.append(c)
        return c

    names = [string(e) for e in extensions]
    names_c = ffi.new("const char *[]", names) if names else ffi.NULL
    messenger = ffi.new(
        "MimiDebugMessengerCreateInfo *",
        {
            "type": lib.MIMI_TYPE_DEBUG_MESSENGER_CREATE_INFO,
            "messageSeverities": int(
                message_severities | DebugMessageSeverityFlags.ERROR
            ),
            "pfnUserCallback": lib.pymimi_cb_mimiDebugMessengerCallback,
        },
    )
    info = ffi.new(
        "MimiInstanceCreateInfo *",
        {
            "type": lib.MIMI_TYPE_INSTANCE_CREATE_INFO,
            "next": messenger,
            "flags": int(flags),
            "applicationInfo": {
                "id": string(id),
                "name": string(name),
                "apiVersion": raw.MIMI_CURRENT_API_VERSION,
            },
            "iconName": string(icon_name),
            "iconFile": string(icon_file),
            "enabledExtensionCount": len(names),
            "enabledExtensionNames": names_c,
            "pfnEventCallback": lib.pymimi_cb_mimiEventCallback,
        },
    )
    instance = ffi.new("MimiInstance *")
    APP.thread = threading.get_ident()
    try:
        check(raw.mimiCreateInstance(info, instance), "mimiCreateInstance")
    except BaseException:
        APP.thread = None
        raise
    APP.instance = instance[0]
    current = _Run(ready)
    _run = current
    try:
        check(lib.mimiRunInstance(APP.instance), "mimiRunInstance")
    finally:
        NodeCore.forget_all()
        lib.mimiDestroyInstance(APP.instance)
        APP.instance = ffi.NULL
        APP.thread = None
        _run = None
    if current.error is not None:
        raise current.error


def exit() -> None:
    """Ends the app: its windows close and `run` returns."""
    check(lib.mimiRequestExit(verify_access()), "mimiRequestExit")


def post(function: Callable[[], object]) -> None:
    """Calls `function` on the app's thread, soon: from any thread."""
    current = _run
    if current is None or not running():
        raise RuntimeError("The app isn't running.")
    handle = ffi.new_handle(function)
    address = key(handle)
    current.handles[address] = handle
    result = lib.mimiPostEvent(APP.instance, handle)
    if result < 0:
        current.handles.pop(address, None)
        check(result, "mimiPostEvent")


def invoke[T](function: Callable[[], T]) -> Future[T]:
    """Calls `function` on the app's thread and gives its result, or its
    exception, as a future: from any thread. On the app's thread it's
    called at once."""
    future: Future[T] = Future()

    def call() -> None:
        if not future.set_running_or_notify_cancel():
            return
        try:
            future.set_result(function())
        except BaseException as error:
            future.set_exception(error)

    if on_ui_thread():
        call()
    else:
        post(call)
    return future


class Timer:
    """Calls a function after an interval, once or again and again, on the
    app's thread, until cancelled."""

    def __init__(
        self, seconds: float, function: Callable[[], object], *, repeat: bool
    ) -> None:
        instance = verify_access()
        current = _run
        assert current is not None
        self._function = function
        self._repeat = repeat
        self._handle = ffi.new_handle(self)
        self._address = key(self._handle)
        info = ffi.new(
            "MimiTimerCreateInfo *",
            {
                "type": lib.MIMI_TYPE_TIMER_CREATE_INFO,
                "flags": lib.MIMI_TIMER_CREATE_REPEAT_BIT if repeat else 0,
                "intervalMilliseconds": max(1, round(seconds * 1000)),
                "userData": self._handle,
            },
        )
        timer = ffi.new("MimiTimer *")
        check(lib.mimiCreateTimer(instance, info, timer), "mimiCreateTimer")
        self._timer: CData = timer[0]
        current.handles[self._address] = self._handle

    @property
    def active(self) -> bool:
        current = _run
        return current is not None and self._address in current.handles

    def cancel(self) -> None:
        """Stops it. Cancelling one that's done does nothing."""
        current = _run
        if current is None or current.handles.pop(self._address, None) is None:
            return
        check(lib.mimiDestroyTimer(self._timer), "mimiDestroyTimer")

    def _fired(self) -> None:
        current = _run
        if not self._repeat and current is not None:
            # A one-shot timer ends as it fires.
            current.handles.pop(self._address, None)
        self._function()


def after(seconds: float, function: Callable[[], object]) -> Timer:
    """Calls `function` once, after `seconds`, on the app's thread."""
    return Timer(seconds, function, repeat=False)


def every(seconds: float, function: Callable[[], object]) -> Timer:
    """Calls `function` every `seconds` on the app's thread, until
    cancelled."""
    return Timer(seconds, function, repeat=True)


# ── The callbacks ───────────────────────────────────────────────────────────


def _fail(error: BaseException) -> None:
    """An exception can't unwind into the platform's loop: the first ends
    the app, and `run` raises it."""
    current = _run
    if current is None or current.error is not None:
        return
    current.error = error
    if running():
        lib.mimiRequestExit(APP.instance)


@ffi.def_extern(name="pymimi_cb_mimiEventCallback")
def _on_event(event: CData, user_data: CData) -> None:
    try:
        _dispatch(event)
    except BaseException as error:
        _fail(error)


def _dispatch(event: CData) -> None:
    current = _run
    if current is None:
        return
    header: CData = ffi.new("MimiEventDataNodeHeader *")
    if lib.mimiGetEventNode(event, header) == 0 and header.node != ffi.NULL:
        node = NodeCore.from_handle(header.node)
        if node is None:
            return
        if event.type == lib.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED:
            node._on_destroyed()
        else:
            node._dispatch(event)
        return
    kind = event.type
    if kind == lib.MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
        ready, current.ready = current.ready, None
        if ready is not None:
            ready()
    elif kind == lib.MIMI_TYPE_EVENT_DATA_POSTED:
        posted: CData = ffi.cast("MimiEventDataPosted *", event)
        address = key(posted.userData)
        handle = current.handles.pop(address, None)
        if handle is not None:
            ffi.from_handle(handle)()
    elif kind == lib.MIMI_TYPE_EVENT_DATA_TIMER_FIRED:
        fired: CData = ffi.cast("MimiEventDataTimerFired *", event)
        handle = current.handles.get(key(fired.userData))
        if handle is not None:
            timer = ffi.from_handle(handle)
            assert isinstance(timer, Timer)
            timer._fired()


@ffi.def_extern(name="pymimi_cb_mimiDebugMessengerCallback")
def _on_message(severity: int, data: CData, user_data: CData) -> None:
    # Nothing may unwind into the library.
    try:
        message = DebugMessage(
            DebugMessageSeverityFlags(severity),
            read_utf8(data.messageId),
            read_utf8(data.functionName),
            read_utf8(data.message),
            Result(data.result),
        )
        if severity & DebugMessageSeverityFlags.ERROR:
            # The call that failed raises it.
            remember(message)
            return
        if len(messages):
            messages.emit(message)
        else:
            print(message, file=sys.stderr)
    except BaseException as error:
        print(f"mitsuami: a message handler failed: {error!r}", file=sys.stderr)
