"""The app: one per process. `run` gives it the thread until its last
window closes, and every event reaches Python through one callback."""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from mitsuami import raw

if TYPE_CHECKING:
    # Imported where invoke needs it: concurrent.futures costs an app that
    # never calls it 3 ms at start.
    from concurrent.futures import Future
from mitsuami.raw import ffi, lib

from . import _instance as instance
from . import _menus as menus
from ._core import (
    ANSWER_READERS,
    APP,
    READERS,
    NodeCore,
    on_ui_thread,
    path_bytes,
    read_utf8,
    running,
    several,
    verify_access,
)
from ._enums import (
    DebugMessageSeverityFlags,
    InstanceCreateFlags,
    Result,
    ToolkitFlags,
)
from ._errors import DebugMessage, check, remember
from ._requests import Request
from ._signal import Signal, ran, runs

type CData = Any

messages: Signal[[DebugMessage]] = Signal()
"""The library's warnings, and its errors at the severities asked for
(errors also raise MitsuamiError from the call). Called on the thread the
call was made on; a handler must not call mitsuami. Without a handler
they're written to standard error."""


# The function `run` calls once the platform has started: taken as it's
# called, as INSTANCE_READY comes once.
_ready: Callable[[], object] | None = None


def run(
    id: str,
    name: str,
    ready: Callable[[], object],
    *,
    extensions: Sequence[str] = (),
    flags: InstanceCreateFlags = InstanceCreateFlags.NONE,
    icon_name: str | None = None,
    icon_file: str | os.PathLike[str] | None = None,
    message_severities: DebugMessageSeverityFlags = (
        DebugMessageSeverityFlags.WARNING | DebugMessageSeverityFlags.ERROR
    ),
    toolkits: ToolkitFlags = ToolkitFlags.NONE,
    created: Callable[[CData], object] | None = None,
) -> None:
    """Runs the app on this thread (the main thread, as macOS needs) until
    its last window closes or `exit()`. `ready` is called once the platform
    has started: make the windows there.

    An exception a handler raises ends the app, and `run` raises it again.
    `extensions` are enabled by name (`MIMI_ROP_extras`): starting fails if
    the library lacks one. `toolkits` are those the app may run on, for a
    library built with two (`gtk-kde`, `win32-fallback`); NONE, any. If
    none of them can run, starting fails (FEATURE_UNSUPPORTED), as it does
    for a library whose toolkit is left out. `created` is called with the
    instance (mitsuami.raw's) once it's made, before its loop starts: for
    what an extension takes only then (testing's scripted services,
    WinUI's menu bar place). No node can be made yet; an exception in it
    ends the run before it starts, and `run` raises it."""
    global _ready
    if running():
        raise RuntimeError("The app is already running: there's one per process.")
    keep: list[object] = []

    def path(value: str | os.PathLike[str] | None) -> object:
        if value is None:
            return ffi.NULL
        c = ffi.new("char[]", path_bytes(value))
        keep.append(c)
        return c

    def string(text: str | None) -> object:
        if text is None:
            return ffi.NULL
        c = ffi.new("char[]", text.encode())
        keep.append(c)
        return c

    names = [string(e) for e in several(extensions, "extensions")]
    names_c = ffi.new("const char *[]", names) if names else ffi.NULL
    messenger: CData = ffi.new(
        "MimiDebugMessengerCreateInfo *",
        {
            "type": lib.MIMI_TYPE_DEBUG_MESSENGER_CREATE_INFO,
            "messageSeverities": int(
                message_severities | DebugMessageSeverityFlags.ERROR
            ),
            "pfnUserCallback": lib.pymimi_cb_mimiDebugMessengerCallback,
        },
    )
    if toolkits:
        selection = ffi.new(
            "MimiToolkitSelectionInfo *",
            {
                "type": lib.MIMI_TYPE_TOOLKIT_SELECTION_INFO,
                "allowedToolkits": int(toolkits),
            },
        )
        keep.append(selection)
        messenger.next = selection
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
            "iconFile": path(icon_file),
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
    try:
        if created is not None:
            created(APP.instance)
        check(lib.mimiRunInstance(APP.instance), "mimiRunInstance")
    finally:
        # Menus first: nothing is sent again as the instance goes. Then the
        # instance, while the binding still has its nodes and handles: the
        # library answers what still waits as it destroys it (cancelled),
        # and its listeners find their own.
        menus.forget()
        raw.mimiDestroyInstance(APP.instance)
        NodeCore.forget_all()
        APP.handles.clear()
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
    if not running():
        raise RuntimeError("The app isn't running.")
    handle = APP.keep(function)
    result = lib.mimiPostCallback(
        APP.instance, lib.pymimi_cb_mimiPostedCallback, handle
    )
    if result < 0:
        APP.release(handle)
        check(result, "mimiPostCallback")


def invoke[T](function: Callable[[], T]) -> Future[T]:
    """Calls `function` on the app's thread and gives its result, or its
    exception, as a future: from any thread. On the app's thread it's
    called at once."""
    from concurrent.futures import Future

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
        # Its firing comes to the listener, in the app's callback's place.
        check(
            lib.mimiSetTimerListener(
                self._timer, lib.pymimi_cb_mimiNodeListener, self._handle
            ),
            "mimiSetTimerListener",
        )

    @property
    def active(self) -> bool:
        return APP.find(self._handle) is self

    def cancel(self) -> None:
        """Stops it. Cancelling one that's done does nothing; on another
        thread than the app's, RuntimeError (and it goes on)."""
        if not self.active:
            return
        verify_access()
        APP.release(self._handle)
        check(lib.mimiDestroyTimer(self._timer), "mimiDestroyTimer")

    def _fired(self) -> None:
        if not self._repeat:
            # A one-shot timer stops as it fires, but it's still the app's
            # to let go of.
            APP.release(self._handle)
            check(lib.mimiDestroyTimer(self._timer), "mimiDestroyTimer")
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
    _guarded(lambda: _dispatch(event), only_if_ran=True)


@ffi.def_extern(name="pymimi_cb_mimiNodeListener")
def _on_listened(event: CData, user_data: CData) -> None:
    """A timer's or a request's listener: what fired or answered, by the
    userData it was set with."""
    _guarded(lambda: _listened(event, user_data))


@ffi.def_extern(name="pymimi_cb_mimiPostedCallback")
def _on_posted(user_data: CData) -> None:
    function = APP.release(user_data)
    if callable(function):
        _guarded(function, follow=function is not menus.refresh_posted)


def _guarded(
    handle: Callable[[], object], *, only_if_ran: bool = False, follow: bool = True
) -> None:
    """Runs what the library called back for. Nothing unwinds into it: an
    exception goes where a handler's goes. What the app's code changed,
    its menus follow (unless `follow` is false: this is their reading): they're
    read again once the turn is over, but not after an event that changed
    nothing they read (`only_if_ran`: no handler heard it, and it reports no
    new value)."""
    if APP.error is not None and not APP.ending:
        # A handler failed where the run couldn't be ended: end it now.
        APP.end()
    try:
        before = runs()
        handle()
        if follow and (not only_if_ran or runs() != before):
            menus.refresh_soon()
    except BaseException as error:
        APP.fail(error)


def _listened(event: CData, user_data: CData) -> None:
    if event.type == lib.MIMI_TYPE_EVENT_DATA_TIMER_FIRED:
        timer = APP.find(user_data)
        if isinstance(timer, Timer):
            timer._fired()
        return
    request: CData = ffi.new("MimiEventDataRequestHeader *")
    if lib.mimiGetEventRequest(event, request) == 0:
        # Its one answer: the listener goes with it.
        answered = APP.release(user_data)
        if isinstance(answered, Request):
            values = ANSWER_READERS[event.type](event)
            answered._answer(int(request.outcome), values)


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
    kind = event.type
    if kind == lib.MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
        ready, _ready = _ready, None
        if ready is not None:
            ran()
            ready()
    elif kind == lib.MIMI_TYPE_EVENT_DATA_MENU_ITEM_CHOSEN:
        # From the app's own menu bar or the tray: no node.
        menus.chosen_without_node(event)
    elif kind == lib.MIMI_TYPE_EVENT_DATA_REOPENED:
        _emit(instance.reopened, event)
    elif kind == lib.MIMI_TYPE_EVENT_DATA_LANGUAGE_CHANGED:
        _emit(instance.language_changed, event)
    elif kind == lib.MIMI_TYPE_EVENT_DATA_NOTIFICATION_ACTIVATED:
        _emit(instance.notification_activated, event)


def _emit(signal: Signal[...], event: CData) -> None:
    """An event's values, as its generated reader reads them, to a signal
    typed by the same registry facts."""
    signal.emit(*READERS[event.type](event))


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
