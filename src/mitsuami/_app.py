"""The app: one per process. `run` gives it the thread until its last
window closes, and every event reaches Python through one callback."""

from __future__ import annotations

import asyncio
import inspect
import sys
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import Future
from typing import Any

from mitsuami import raw
from mitsuami.raw import ffi, lib

from . import _menus as menus
from ._asyncio import GuestEventLoop
from ._core import (
    ANSWER_READERS,
    APP,
    NodeCore,
    on_ui_thread,
    read_utf8,
    running,
    verify_access,
)
from ._enums import DebugMessageSeverityFlags, InstanceCreateFlags, Result
from ._errors import DebugMessage, check, remember
from ._requests import Request
from ._signal import Signal

type CData = Any

messages: Signal[[DebugMessage]] = Signal()
"""The library's warnings, and its errors at the severities asked for
(errors also raise MitsuamiError from the call). Called on the thread the
call was made on; a handler must not call mitsuami. Without a handler
they're written to standard error."""


# The function `run` calls once the platform has started: taken as it's
# called, as INSTANCE_READY comes once.
_ready: Callable[[], object] | None = None

# asyncio's loop while the app runs.
_loop: GuestEventLoop | None = None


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
    has started: make the windows there. It may be an async function, which
    runs as a task: asyncio's loop runs on this thread with the app's, so
    tasks, `await` and `asyncio.sleep` work in handlers too, and a Request
    is awaited.

    An exception a handler raises ends the app, and `run` raises it again.
    `extensions` are enabled by name (`MIMI_ROP_extras`): starting fails if
    the library lacks one."""
    global _ready, _loop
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
    APP.error = None
    APP.ending = False
    _ready = ready
    loop = GuestEventLoop()
    _loop = loop
    try:
        loop._start()
        check(lib.mimiRunInstance(APP.instance), "mimiRunInstance")
    finally:
        # Tasks left are cancelled, and end before the nodes go.
        _loop = None
        loop._finish()
        NodeCore.forget_all()
        APP.handles.clear()
        menus.forget()
        lib.mimiDestroyInstance(APP.instance)
        APP.instance = ffi.NULL
        APP.thread = None
        _ready = None
    error, APP.error = APP.error, None
    if error is not None:
        raise error


def exit() -> None:
    """Ends the app: its windows close and `run` returns."""
    check(lib.mimiRequestExit(verify_access()), "mimiRequestExit")


def post(function: Callable[[], object]) -> None:
    """Calls `function` on the app's thread, soon: from any thread."""
    if not APP.post(function):
        raise RuntimeError("The app isn't running.")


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
        self._function = function
        self._repeat = repeat
        self._handle = APP.keep(self)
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
        try:
            check(lib.mimiCreateTimer(instance, info, timer), "mimiCreateTimer")
        except BaseException:
            APP.release(self._handle)
            raise
        self._timer: CData = timer[0]

    @property
    def active(self) -> bool:
        return APP.find(self._handle) is self

    def cancel(self) -> None:
        """Stops it. Cancelling one that's done does nothing."""
        if APP.release(self._handle) is None:
            return
        check(lib.mimiDestroyTimer(self._timer), "mimiDestroyTimer")

    def _fired(self) -> None:
        if not self._repeat:
            # A one-shot timer ends as it fires.
            APP.release(self._handle)
        self._function()


def after(seconds: float, function: Callable[[], object]) -> Timer:
    """Calls `function` once, after `seconds`, on the app's thread."""
    return Timer(seconds, function, repeat=False)


def every(seconds: float, function: Callable[[], object]) -> Timer:
    """Calls `function` every `seconds` on the app's thread, until
    cancelled."""
    return Timer(seconds, function, repeat=True)


# ── The callbacks ───────────────────────────────────────────────────────────


@ffi.def_extern(name="pymimi_cb_mimiEventCallback")
def _on_event(event: CData, user_data: CData) -> None:
    if APP.error is not None and not APP.ending:
        # A handler failed where the run couldn't be ended: end it now.
        APP.end()
    loop = _loop
    try:
        _dispatch(event)
    except BaseException as error:
        APP.fail(error)
    if loop is not None:
        # What the app's code scheduled may be due before asyncio's wait.
        loop._wake()


def _dispatch(event: CData) -> None:
    global _ready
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
    request: CData = ffi.new("MimiEventDataRequestHeader *")
    if lib.mimiGetEventRequest(event, request) == 0 and request.request != ffi.NULL:
        answered = APP.release(request.userData)
        if isinstance(answered, Request):
            values = ANSWER_READERS[event.type](event)
            answered._answer(int(request.outcome), values)
        return
    kind = event.type
    if kind == lib.MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
        ready, _ready = _ready, None
        if ready is not None:
            result = ready()
            if inspect.iscoroutine(result):
                # Started now, to its first await: an app with no window
                # at the end of this turn ends.
                task = asyncio.eager_task_factory(asyncio.get_running_loop(), result)
                task.add_done_callback(_task_done)
            elif inspect.isawaitable(result):
                asyncio.ensure_future(result).add_done_callback(_task_done)
    elif kind == lib.MIMI_TYPE_EVENT_DATA_POSTED:
        posted: CData = ffi.cast("MimiEventDataPosted *", event)
        function = APP.release(posted.userData)
        if callable(function):
            function()
    elif kind == lib.MIMI_TYPE_EVENT_DATA_MENU_ITEM_CHOSEN:
        # From the app's own menu bar: no node.
        menus.chosen_without_node(event)
    elif kind == lib.MIMI_TYPE_EVENT_DATA_TIMER_FIRED:
        fired: CData = ffi.cast("MimiEventDataTimerFired *", event)
        timer = APP.find(fired.userData)
        if isinstance(timer, Timer):
            timer._fired()


def _task_done(task: asyncio.Future[object]) -> None:
    """`ready`'s task: its exception ends the app at once, as a handler's."""
    if not task.cancelled() and task.exception() is not None:
        error = task.exception()
        assert error is not None
        APP.fail(error)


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
