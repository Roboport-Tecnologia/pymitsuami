"""The app's state and what every node class stands on.

The generated classes (_nodes.py) give each kind its properties and
events; this is how they reach the C API: the live nodes by handle, the
property setters, the signals, children, layout and the event dispatch.
"""

from __future__ import annotations

import os
import sys
import threading
import weakref
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Final, cast, override

from mitsuami.raw import ffi, lib

from ._enums import Toolkit
from ._errors import check
from ._signal import Signal, ran
from ._values import Color, Track

if TYPE_CHECKING:
    # Every node is a Node (_nodes.py's base of every kind's class): what
    # the accessors below give, though this module comes first.
    from ._nodes import Node

type CData = Any

# A property's value before any set that the platform picks: the getter
# reads None until the app sets one.
PLATFORM: Final = object()


class _App:
    """The one instance's state: one per process, as the C API has it."""

    def __init__(self) -> None:
        self.instance: CData = ffi.NULL
        self.thread: int | None = None
        # What userData points to while the library holds it (posted
        # functions, timers, requests), by the address of cffi's handle.
        self.handles: dict[int, CData] = {}
        # The first exception a handler raised: it ended the run, and the
        # run raises it.
        self.error: BaseException | None = None
        self.ending = False

    def fail(self, error: BaseException) -> None:
        """An exception a handler raised, which can't unwind into the
        platform's loop. With handlers on `unhandled_exception`, they get it
        and the app goes on; without (or if one raises), the first ends the
        app, and `run` raises it. SystemExit and KeyboardInterrupt always end
        it."""
        if isinstance(error, Exception) and len(unhandled_exception):
            try:
                unhandled_exception.emit(error)
                return
            except BaseException as again:
                error = again
        if self.error is not None:
            return
        self.error = error
        self.end()

    def end(self) -> None:
        """Ends the run for the error. A callback that may make only some
        calls (a draw callback: the canvas') can't, so then the next event
        ends it, and a posted one makes sure one comes."""
        if self.instance == ffi.NULL or self.ending:
            return
        if lib.mimiRequestExit(self.instance) >= 0:
            self.ending = True
        else:
            lib.mimiPostEvent(self.instance, ffi.NULL)

    def keep(self, value: object) -> CData:
        """A handle for `value` to give the library as userData, kept until
        `release`."""
        handle = ffi.new_handle(value)
        self.handles[key(handle)] = handle
        return handle

    def release(self, user_data: CData) -> object | None:
        """What a userData was given for, let go; None if it's gone."""
        handle = self.handles.pop(key(user_data), None)
        return None if handle is None else ffi.from_handle(handle)

    def find(self, user_data: CData) -> object | None:
        """What a userData was given for, kept."""
        handle = self.handles.get(key(user_data))
        return None if handle is None else ffi.from_handle(handle)


APP = _App()

unhandled_exception: Signal[[Exception]] = Signal()
"""An exception a handler raised (an event's, a timer's, a request's, a
draw or build function's), which can't go back into the platform's loop.
Without a handler the first ends the app and `run` raises it: what you
want while developing. A released app connects one, to report the error
and keep the user's work: the app then goes on. If a handler raises, the
app ends."""


def running() -> bool:
    return bool(APP.instance != ffi.NULL)


def on_ui_thread() -> bool:
    return running() and threading.get_ident() == APP.thread


def verify_access() -> CData:
    """The instance, if this is the app's thread with the app running; else
    RuntimeError saying what to do."""
    if not running():
        raise RuntimeError(
            "The app isn't running: make nodes in the ready function "
            "mitsuami.run calls."
        )
    if threading.get_ident() != APP.thread:
        raise RuntimeError(
            "mitsuami is used on the app's thread only: get there with "
            "mitsuami.post or mitsuami.invoke."
        )
    return APP.instance


# ── Strings and paths, in the C API's encodings ─────────────────────────────


def utf8(text: str) -> bytes:
    """A string as the C API takes it: UTF-8, NUL-terminated by cffi."""
    if "\0" in text:
        raise ValueError("a string passed to mitsuami can't hold a NUL")
    return text.encode()


def read_utf8(c: CData) -> str:
    if c == ffi.NULL:
        return ""
    data = ffi.string(c)
    assert isinstance(data, bytes)
    return data.decode(errors="replace")


def several[T](values: Sequence[T], what: str) -> Sequence[T]:
    """`values`, refused if it's one string or path where several are
    asked for: Python would take each of its characters for one, and a
    path's first ("." for "./a") may name the working directory."""
    if isinstance(values, (str, bytes, os.PathLike)):
        raise TypeError(f"{what}: give a sequence of them, not one: {values!r}")
    return values


def path_bytes(path: str | os.PathLike[str]) -> bytes:
    """A path in the platform's own encoding (path="true" in the registry):
    its bytes on Unix, WTF-8 on Windows, where a name may hold lone
    surrogates."""
    if sys.platform == "win32":
        data = os.fspath(path).encode("utf-8", "surrogatepass")
    else:
        data = os.fsencode(path)
    if b"\0" in data:
        raise ValueError("a path passed to mitsuami can't hold a NUL")
    return data


def read_path(c: CData) -> Path:
    data = ffi.string(c)
    assert isinstance(data, bytes)
    if sys.platform == "win32":
        return Path(data.decode("utf-8", "surrogatepass"))
    return Path(os.fsdecode(data))


def read_platform(c: CData) -> str:
    """Text in the platform's own encoding that isn't a path (a launch's
    arguments), as Python gives sys.argv: on Unix its bytes decoded as the
    file system's, any that don't decode kept (surrogateescape); on
    Windows WTF-8."""
    data = ffi.string(c)
    assert isinstance(data, bytes)
    if sys.platform == "win32":
        return data.decode("utf-8", "surrogatepass")
    return os.fsdecode(data)


def key(handle: CData) -> int:
    """A handle as a number: what the live nodes are found by."""
    return int(ffi.cast("uintptr_t", handle))


# ── Nodes ───────────────────────────────────────────────────────────────────

# An event's values from its struct, by its structure type: the generated
# readers, one per event struct.
READERS: dict[int, Callable[[CData], tuple[object, ...]]] = {}

# A request's answer's values from its struct, by its structure type: the
# generated readers, one per answer struct.
ANSWER_READERS: dict[int, Callable[[CData], tuple[object, ...]]] = {}

# The node events hand-written code handles (menus, keys, file drops,
# rows), by structure type: each module registers its own.
HAND_WRITTEN_EVENTS: dict[int, Callable[[NodeCore, CData], None]] = {}

# The class of each kind, for nodes the library made: the generated ones,
# then the hand-written classes that extend them.
KIND_CLASSES: dict[int, type[NodeCore]] = {}

# MimiLayoutInfo's members by the Python name of their property: the C
# member, its mask bit, the count member of an array, and the array's
# element type.
LAYOUT_MEMBERS: dict[str, tuple[str, int, str | None, str | None]] = {}

# The property that has a node's menu built as it opens, by the menu's
# target (target= on the property). Filled by the generated `_nodes`.
MENU_BUILDS: dict[int, int] = {}

# The events that carry a property's new value, as the user changed it
# (reports= on a member), by structure type. Filled by the generated `_nodes`.
REPORTING_EVENTS: set[int] = set()


class NodeCore:
    """A node of mitsuami's tree: what every node class shares."""

    # Each class's events: the structure type to the signal's name.
    _EVENTS: ClassVar[Mapping[int, str]] = dict[int, str]()

    # The nodes alive, by handle: events find their node here. A node in a
    # tree (its root a window, or a node the library put somewhere) is kept
    # here, with its handlers, as long as the tree has it. A loose one (made
    # and not put anywhere yet, or detached) is in `_loose`, which keeps it
    # only while the app does: when nothing references it, its root is
    # destroyed (`_collect`), as nothing could put it anywhere again.
    _live: ClassVar[dict[int, NodeCore]] = {}
    _loose: ClassVar[weakref.WeakValueDictionary[int, NodeCore]] = (
        weakref.WeakValueDictionary()
    )

    # How many nodes have `window_changed` handlers: while none do, moving a
    # node costs no walk of its tree.
    _window_listeners: ClassVar[int] = 0

    def __init__(self, handle: CData, *, adopted: bool = False) -> None:
        self._handle = handle
        self._values: dict[str, object] = {}
        self._signals: dict[str, Signal[...]] = {}
        self._parent: NodeCore | None = None
        self._children: list[NodeCore] = []
        self._destroyed = False
        self._destroyed_signal: Signal[[]] = Signal()
        self._window_signal: Signal[[Node | None]] | None = None
        # Whether it's one of `_window_listeners`: its own, so a handler
        # disconnected after its destruction isn't counted out twice.
        self._window_counted = False
        self._native_tweak: Callable[[int], object] | None = None
        self._finalizer: weakref.finalize[..., object] | None = None
        # The view whose row (or cell) container it is: the library holds it,
        # though it has no parent while it's built, and it's in that view's
        # window. Its rows' containers, for a view.
        self._row_of: NodeCore | None = None
        self._row_containers: dict[int, NodeCore] = {}
        NodeCore._live[key(handle)] = self
        # One just made has no parent yet: only an adopted one may.
        _settle(self, None if adopted else _is_loose_root(self, ask=False))

    @property
    def handle(self) -> CData:
        """The C API's handle, for mitsuami.raw calls."""
        return self._handle

    @property
    def is_destroyed(self) -> bool:
        """Whether it was destroyed: every call on it fails now. True as soon
        as the library has destroyed it (with its window, or as the app
        ends), before its own `destroyed` comes."""
        return self._destroyed or not lib.mimiIsNodeValid(self._handle)

    @property
    def parent(self) -> Node | None:
        """The node it's in, or None while it's in no tree."""
        return cast("Node | None", self._parent)

    @property
    def children(self) -> tuple[Node, ...]:
        """The nodes in it, in order."""
        return cast("tuple[Node, ...]", tuple(self._children))

    @property
    def window(self) -> Node | None:
        """The window it's in, if it's in one: its root, when that's a
        window."""
        node = _root(self)
        window_class = KIND_CLASSES.get(lib.MIMI_NODE_KIND_WINDOW)
        if window_class is not None and isinstance(node, window_class):
            return cast("Node", node)
        return None

    @property
    def window_changed(self) -> Signal[[Node | None]]:
        """It was put in a window, or taken out of one, with the tree it's
        in: the window it's in now, or None. A node is built before it's
        put anywhere, so this is how it learns its window, to add a
        toolbar item or a window's menus there. Not for its own
        destruction, which `destroyed` tells; and a handler connected
        while it's in a window hears only the next change: read `window`
        first."""
        if self._window_signal is None:

            def count(on: bool) -> None:
                if on and not self._destroyed and not self._window_counted:
                    self._window_counted = True
                    NodeCore._window_listeners += 1
                elif not on and self._window_counted:
                    self._window_counted = False
                    NodeCore._window_listeners -= 1

            self._window_signal = Signal(count)
        return self._window_signal

    def set_native_tweak(
        self, toolkit: Toolkit, tweak: Callable[[int], object] | None
    ) -> None:
        """Runs `tweak` on its native object, for a setting only that
        toolkit has, when the library is `toolkit`'s; on another it does
        nothing, so an app gives one per toolkit. None takes it away.

        `tweak` gets the object's address: an `NSView *` (AppKit), a WinUI
        element's `IInspectable *`, a Win32 control's `HWND`, a
        `GtkWidget *`, a `QQuickItem *` (Qt).
        Wrap it with the toolkit's own binding (`objc.objc_object(
        c_void_p=address)`, `shiboken6.wrapInstance(address, QQuickItem)`)
        or call the toolkit through ctypes. It runs after the node's
        properties are set and again when they change, so what it sets
        wins: keep it idempotent. It may make no mitsuami calls. An
        exception in it ends the app, as a handler's does.

        It needs the toolkit's native extension: `run(...,
        extensions=[*mi.native_extensions()])`."""
        from ._native import set_tweak

        set_tweak(self, toolkit, tweak)

    @property
    def destroyed(self) -> Signal[[]]:
        """It's gone: the last thing it hears."""
        return self._destroyed_signal

    def destroy(self) -> None:
        """Destroys it and everything in it. It's out of the tree when this
        returns; each node's `destroyed` comes on the next turn."""
        if self._destroyed:
            return
        if not lib.mimiIsNodeValid(self._handle):
            # The library destroyed it already (with its parent, its window,
            # the app), and its NODE_DESTROYED is still to come: a handler of
            # another node's `destroyed` may meet it so.
            self._mark_destroyed()
            return
        check(lib.mimiDestroyNode(self._handle), "mimiDestroyNode")
        if self._parent is not None:
            self._parent._children.remove(self)
        self._parent = None
        self._mark_destroyed()

    def _mark_destroyed(self) -> None:
        # Held until its NODE_DESTROYED, which comes on the next turn: a
        # loose node the app drops meanwhile still hears its `destroyed`.
        self._destroyed = True
        if self._finalizer is not None:
            self._finalizer.detach()
            self._finalizer = None
        k = key(self._handle)
        if NodeCore._loose.pop(k, None) is not None:
            NodeCore._live[k] = self
        for child in self._children:
            child._mark_destroyed()

    @override
    def __repr__(self) -> str:
        return f"{type(self).__name__}({key(self._handle)})"

    @staticmethod
    def from_handle(handle: CData) -> Node | None:
        """The node behind a handle, if it's alive."""
        k = key(handle)
        found = NodeCore._live.get(k) or NodeCore._loose.get(k)
        return cast("Node | None", found)

    @staticmethod
    def adopt(handle: CData) -> Node:
        """The node behind a handle, made for it if Python has none yet: a
        node the library made (a scroll view's content, an extension's
        part), as its kind's class."""
        found = NodeCore.from_handle(handle)
        if found is not None:
            return found
        kind: CData = ffi.new("MimiNodeKind *")
        check(lib.mimiGetNodeKind(handle, kind), "mimiGetNodeKind")
        # An extension's kind this package has no class for is a plain node.
        cls = KIND_CLASSES.get(int(kind[0]), KIND_CLASSES.get(0, NodeCore))
        node = cls.__new__(cls)
        NodeCore.__init__(node, handle, adopted=True)
        node._adopted()
        return cast("Node", node)

    def _adopted(self) -> None:
        """Sets up what a hand-written class keeps, for a node made by
        `adopt` rather than its constructor."""

    # ── Construction ────────────────────────────────────────────────────────

    @staticmethod
    def _create(kind: int, text: str | None, path: bool = False) -> CData:
        instance = verify_access()
        text_c: object = ffi.NULL
        if text is not None:
            text_c = ffi.new("char[]", path_bytes(text) if path else utf8(text))
        info = ffi.new(
            "MimiNodeCreateInfo *",
            {"type": lib.MIMI_TYPE_NODE_CREATE_INFO, "kind": kind, "text": text_c},
        )
        node = ffi.new("MimiNode *")
        check(lib.mimiCreateNode(instance, info, node), "mimiCreateNode")
        return node[0]

    def _configure(self, options: Mapping[str, object]) -> None:
        """A constructor's keyword arguments: each property set, each
        `on_<event>` connected."""
        cls = type(self)
        # A range clamps the value: it's set first.
        ordered = sorted(options.items(), key=lambda item: item[0] != "range")
        for name, value in ordered:
            if name.startswith("on_"):
                signal = getattr(self, name[3:], None)
                if not isinstance(signal, Signal):
                    raise TypeError(f"{cls.__name__} has no event {name[3:]!r}")
                signal.connect(cast("Callable[..., object]", value))
            elif isinstance(getattr(cls, name, None), property):
                setattr(self, name, value)
            else:
                raise TypeError(f"{cls.__name__} has no property {name!r}")

    # ── Properties ──────────────────────────────────────────────────────────

    def _get(self, name: str, default: object) -> object:
        """A property's value: the last set, or its default (None while the
        platform picks it)."""
        value = self._values.get(name, default)
        return None if value is PLATFORM else value

    # The library holds every property (the getters, §9): what was set, or
    # what the user changed since, or the property's default. A getter
    # here reads it; None where the platform picks the value and nothing
    # was set. A set equal to what the library holds is skipped, as some
    # platforms reset a control's state on any set (a field's caret).

    def _get_text(self, prop: int) -> str:
        return read_utf8(self._two_call_text(prop))

    def _get_path(self, prop: int) -> Path:
        return read_path(self._two_call_text(prop))

    def _two_call_text(self, prop: int) -> CData:
        count = ffi.new("uint32_t *")
        check(
            lib.mimiGetTextProperty(self._handle, prop, 0, count, ffi.NULL),
            "mimiGetTextProperty",
        )
        buffer = ffi.new("char[]", max(count[0], 1))
        check(
            lib.mimiGetTextProperty(self._handle, prop, count[0], count, buffer),
            "mimiGetTextProperty",
        )
        return buffer

    def _get_bool(self, prop: int) -> bool:
        return bool(self._bool(prop)[1])

    def _get_platform_bool(self, prop: int) -> bool | None:
        is_set, value = self._bool(prop)
        return bool(value) if is_set else None

    def _bool(self, prop: int) -> tuple[bool, bool]:
        is_set = ffi.new("MimiBool32 *")
        value = ffi.new("MimiBool32 *")
        check(
            lib.mimiGetBoolProperty(self._handle, prop, is_set, value),
            "mimiGetBoolProperty",
        )
        return bool(is_set[0]), bool(value[0])

    def _get_number(self, prop: int) -> float:
        return self._number(prop)[1]

    def _get_platform_number(self, prop: int) -> float | None:
        is_set, value = self._number(prop)
        return value if is_set else None

    def _number(self, prop: int) -> tuple[bool, float]:
        is_set = ffi.new("MimiBool32 *")
        value = ffi.new("double *")
        check(
            lib.mimiGetNumberProperty(self._handle, prop, is_set, value),
            "mimiGetNumberProperty",
        )
        return bool(is_set[0]), float(value[0])

    def _get_index(self, prop: int) -> int:
        value = ffi.new("int32_t *")
        check(
            lib.mimiGetIndexProperty(self._handle, prop, ffi.NULL, value),
            "mimiGetIndexProperty",
        )
        return int(value[0])

    def _get_enum[E](self, prop: int, enum: Callable[[int], E]) -> E:
        value = ffi.new("int32_t *")
        check(
            lib.mimiGetEnumProperty(self._handle, prop, ffi.NULL, value),
            "mimiGetEnumProperty",
        )
        return enum(int(value[0]))

    def _get_color(self, prop: int) -> Color | None:
        is_set = ffi.new("MimiBool32 *")
        value = ffi.new("MimiColor *")
        check(
            lib.mimiGetColorProperty(self._handle, prop, is_set, value),
            "mimiGetColorProperty",
        )
        # Without a colour of its own, it's the platform's.
        return Color._from_c(value[0]) if is_set[0] else None

    def _get_strings(self, prop: int) -> tuple[str, ...]:
        total = ffi.new("uint32_t *")
        count = ffi.new("uint32_t *")
        out: list[str] = []
        index = 0
        while True:
            check(
                lib.mimiGetStringsProperty(
                    self._handle, prop, index, total, 0, count, ffi.NULL
                ),
                "mimiGetStringsProperty",
            )
            if index >= total[0]:
                return tuple(out)
            buffer = ffi.new("char[]", max(count[0], 1))
            check(
                lib.mimiGetStringsProperty(
                    self._handle, prop, index, total, count[0], count, buffer
                ),
                "mimiGetStringsProperty",
            )
            out.append(read_utf8(buffer))
            index += 1

    def _holds(self, same: Callable[[], bool]) -> bool:
        """Whether the library holds the value a set would give already. A
        node destroyed holds nothing: its set fails, and says why."""
        return not self._destroyed and same()

    def _set_text(self, prop: int, value: str) -> None:
        if self._holds(lambda: self._get_text(prop) == value):
            return
        check(
            lib.mimiSetTextProperty(self._handle, prop, utf8(value)),
            "mimiSetTextProperty",
        )

    def _set_path(self, prop: int, value: str | os.PathLike[str]) -> None:
        if self._holds(lambda: self._get_path(prop) == Path(value)):
            return
        check(
            lib.mimiSetTextProperty(self._handle, prop, path_bytes(value)),
            "mimiSetTextProperty",
        )

    def _set_bool(self, prop: int, value: bool) -> None:
        # While the platform picks it, the first set always goes.
        if self._holds(lambda: self._bool(prop) == (True, bool(value))):
            return
        check(
            lib.mimiSetBoolProperty(self._handle, prop, bool(value)),
            "mimiSetBoolProperty",
        )

    def _set_number(self, prop: int, value: float) -> None:
        if self._holds(lambda: self._number(prop) == (True, float(value))):
            return
        check(
            lib.mimiSetNumberProperty(self._handle, prop, float(value)),
            "mimiSetNumberProperty",
        )

    def _set_index(self, prop: int, value: int) -> None:
        if self._holds(lambda: self._get_index(prop) == int(value)):
            return
        check(
            lib.mimiSetIndexProperty(self._handle, prop, int(value)),
            "mimiSetIndexProperty",
        )

    def _set_enum(self, prop: int, value: int) -> None:
        if self._holds(lambda: self._get_enum(prop, int) == int(value)):
            return
        check(
            lib.mimiSetEnumProperty(self._handle, prop, int(value)),
            "mimiSetEnumProperty",
        )

    def _set_color(self, prop: int, value: Color) -> None:
        if self._holds(lambda: self._get_color(prop) == value):
            return
        check(
            lib.mimiSetColorProperty(self._handle, prop, value._c()),
            "mimiSetColorProperty",
        )

    def _set_strings(self, prop: int, value: Sequence[str]) -> None:
        values = tuple(several(value, "strings"))
        if self._holds(lambda: self._get_strings(prop) == values):
            return
        # Kept referenced until the call returns.
        strings = [ffi.new("char[]", utf8(s)) for s in values]
        array = ffi.new("const char *[]", strings)
        check(
            lib.mimiSetStringsProperty(self._handle, prop, len(values), array),
            "mimiSetStringsProperty",
        )

    # ── Events ──────────────────────────────────────────────────────────────

    def _signal(self, name: str, enabler: int | None = None) -> Signal[...]:
        """An event's signal, made when first asked for. An event a property
        turns on (`enabler`) has it set while it has handlers."""
        signal = self._signals.get(name)
        if signal is None:
            if enabler is None:
                signal = Signal()
            else:
                prop = enabler

                def enable(on: bool) -> None:
                    if not self._destroyed:
                        check(
                            lib.mimiSetBoolProperty(self._handle, prop, on),
                            "mimiSetBoolProperty",
                        )

                signal = Signal(enable)
            self._signals[name] = signal
        return signal

    def _dispatch(self, event: CData) -> None:
        if event.type in REPORTING_EVENTS:
            # A menu may read the property, whether or not a handler hears.
            ran()
        name = type(self)._EVENTS.get(event.type)
        if name is None:
            handler = HAND_WRITTEN_EVENTS.get(event.type)
            if handler is not None:
                handler(self, event)
            else:
                self._dispatch_more(event)
            return
        signal = self._signals.get(name)
        if signal is not None and len(signal):
            # Read only for a handler: an event none hears costs no decoding.
            signal.emit(*READERS[event.type](event))

    def _dispatch_more(self, event: CData) -> None:
        """A subclass's own events, that the generated dispatch leaves."""

    def _on_destroyed(self) -> None:
        self._destroyed = True
        if self._finalizer is not None:
            self._finalizer.detach()
            self._finalizer = None
        k = key(self._handle)
        held = NodeCore._live.pop(k, None)
        loose = NodeCore._loose.pop(k, None)
        if held is None and loose is None:
            return
        if self._parent is not None and self in self._parent._children:
            self._parent._children.remove(self)
        self._parent = None
        self._children.clear()
        if self._row_of is not None:
            self._row_of._row_containers.pop(k, None)
        if self._window_counted:
            self._window_counted = False
            NodeCore._window_listeners -= 1
        self._window_signal = None
        self._destroyed_signal.emit()

    @staticmethod
    def forget_all() -> None:
        """The app ended: every node left goes."""
        for node in [*NodeCore._live.values(), *NodeCore._loose.values()]:
            node._on_destroyed()

    # ── Children, for the kinds that hold them ──────────────────────────────

    def _child_host(self) -> NodeCore:
        """The node children are added to: a scroll view's content, for one."""
        return self

    def _add_children(self, children: Sequence[NodeCore]) -> None:
        host = self._child_host()
        if not children:
            return
        handles = ffi.new("MimiNode[]", [c._handle for c in children])
        check(
            lib.mimiAppendChildren(host._handle, len(children), handles),
            "mimiAppendChildren",
        )
        windows = [_window_of(child) for child in children]
        # Where they went is one tree: whether it's loose is asked once.
        loose = _is_loose_root(_parent_root(host))
        for child in children:
            host._took(child, notify=False, loose=loose)
        for child, window in zip(children, windows, strict=True):
            _moved(child, window)

    def _insert_child(self, index: int, child: NodeCore) -> None:
        host = self._child_host()
        check(
            lib.mimiInsertChild(host._handle, child._handle, index),
            "mimiInsertChild",
        )
        window = _window_of(child)
        if child._parent is not None:
            child._parent._children.remove(child)
        host._children.insert(min(index, len(host._children)), child)
        child._parent = host
        _settle(child)
        _moved(child, window)

    def _took(
        self, child: NodeCore, *, notify: bool = True, loose: bool | None = None
    ) -> None:
        """A child the library put in it, or a call above did: `loose`, if
        the caller knows whether its tree is."""
        window = _window_of(child) if notify else None
        if child._parent is not None:
            child._parent._children.remove(child)
        self._children.append(child)
        child._parent = self
        _settle(child, loose)
        if notify:
            _moved(child, window)

    def _detach(self) -> None:
        check(lib.mimiDetachNode(self._handle), "mimiDetachNode")
        window = _window_of(self)
        if self._parent is not None:
            self._parent._children.remove(self)
        self._parent = None
        _settle(self)
        _moved(self, window)

    def _set_children(self, children: Sequence[NodeCore]) -> None:
        host = self._child_host()
        handles = ffi.new("MimiNode[]", [c._handle for c in children])
        before = {id(c): _window_of(c) for c in [*host._children, *children]}
        check(
            lib.mimiSetChildren(host._handle, len(children), handles),
            "mimiSetChildren",
        )
        staying = {id(c) for c in children}
        gone = [c for c in host._children if id(c) not in staying]
        for child in host._children:
            child._parent = None
        host._children = []
        for child in children:
            host._took(child, notify=False)
        for child in gone:
            _settle(child)
        for child in [*children, *gone]:
            _moved(child, before[id(child)])

    def _clear_children(self) -> None:
        # Out of the tree in one call, then destroyed: taking each out of
        # the list in turn would cost the list's length each.
        host = self._child_host()
        children = host._children
        if not children:
            return
        check(lib.mimiSetChildren(host._handle, 0, ffi.NULL), "mimiSetChildren")
        host._children = []
        for child in children:
            child._parent = None
            child.destroy()

    def _iter_children(self) -> Iterator[NodeCore]:
        return iter(tuple(self._child_host()._children))

    # ── Layout ──────────────────────────────────────────────────────────────

    def _layout_info(self) -> CData:
        """Its layout as the library holds it: every member filled, the grid's
        tracks counted but not given (`_grid_tracks`)."""
        info = ffi.new("MimiLayoutInfo *", {"type": lib.MIMI_TYPE_LAYOUT_INFO})
        check(lib.mimiGetLayout(self._handle, info), "mimiGetLayout")
        return info

    def _grid_tracks(self, axis: int) -> tuple[Track, ...]:
        """A grid's rows' or columns' tracks (its layout's mask bit)."""
        count = ffi.new("uint32_t *")
        check(
            lib.mimiGetGridTracks(self._handle, axis, 0, count, ffi.NULL),
            "mimiGetGridTracks",
        )
        tracks = ffi.new("MimiTrack[]", count[0])
        check(
            lib.mimiGetGridTracks(self._handle, axis, count[0], count, tracks),
            "mimiGetGridTracks",
        )
        return tuple(Track._from_c(tracks[i]) for i in range(count[0]))

    def _layout_set(self, name: str, value: object) -> None:
        """Sets one of MimiLayoutInfo's members. The others its mask bit
        covers are set again as the library holds them."""
        member, bit, count, element = LAYOUT_MEMBERS[name]
        info = self._layout_info()
        info.mask = bit
        keep: list[object] = []
        _write_member(info, member, count, element, value, keep)
        check(lib.mimiSetLayout(self._handle, info), "mimiSetLayout")


def _root(node: NodeCore) -> NodeCore:
    """The top of the tree it's in: past a row's container, its view's."""
    while True:
        if node._parent is not None:
            node = node._parent
        elif node._row_of is not None:
            node = node._row_of
        else:
            return node


def _parent_root(node: NodeCore) -> NodeCore:
    """The top of the tree it's in, by Python's parents."""
    while node._parent is not None:
        node = node._parent
    return node


def _settle(node: NodeCore, loose: bool | None = None) -> None:
    """Holds `node` and what's in it as its root says, after it was made or
    moved: in a tree, strongly; loose, weakly, with a finalizer on the
    root. `loose` is its tree's, where the caller knows it."""
    root = _parent_root(node)
    if loose is None:
        loose = _is_loose_root(root)
    if node._finalizer is not None:
        # Only a loose root has one: it may be one no longer.
        node._finalizer.detach()
        node._finalizer = None
    # What's in it is held as it is: walked only when that changes, so a
    # tree built from the bottom up isn't walked again at each level.
    if (key(node._handle) in NodeCore._loose) != loose:
        stack = [node]
        while stack:
            current = stack.pop()
            k = key(current._handle)
            if loose:
                NodeCore._live.pop(k, None)
                NodeCore._loose[k] = current
            else:
                NodeCore._loose.pop(k, None)
                NodeCore._live[k] = current
            stack.extend(current._children)
    if loose and node is root:
        node._finalizer = weakref.finalize(node, _collect, node._handle)


def _is_loose_root(root: NodeCore, *, ask: bool = True) -> bool:
    """Whether a node Python knows no parent of is in no tree: not a window,
    and the library has no parent for it either (an extension's part has
    one), which isn't asked for a node just made (`ask`)."""
    window_class = KIND_CLASSES.get(lib.MIMI_NODE_KIND_WINDOW)
    if root._row_of is not None or (
        window_class is not None and isinstance(root, window_class)
    ):
        return False
    if not ask:
        return True
    parent = ffi.new("MimiNode *")
    if lib.mimiGetParent(root._handle, parent) < 0:
        return False
    return bool(parent[0] == ffi.NULL)


def _collect(handle: CData) -> None:
    """A loose node nothing references any more: destroyed on the app's
    thread, posted, as a collection may come anywhere (inside a draw or a
    build callback). If it was put somewhere meanwhile, or adopted again,
    it's left."""
    if APP.instance == ffi.NULL:
        return  # The app ended: the library let its nodes go.

    def destroy() -> None:
        parent = ffi.new("MimiNode *")
        if (
            lib.mimiIsNodeValid(handle)
            and NodeCore.from_handle(handle) is None
            and lib.mimiGetParent(handle, parent) >= 0
            and parent[0] == ffi.NULL
        ):
            lib.mimiDestroyNode(handle)

    user_data = APP.keep(destroy)
    if (
        lib.mimiPostCallback(APP.instance, lib.pymimi_cb_mimiPostedCallback, user_data)
        < 0
    ):
        APP.release(user_data)


def _window_of(node: NodeCore) -> NodeCore | None:
    """The window a node is in, read only while some node listens for a
    change of it."""
    return node.window if NodeCore._window_listeners else None


def _moved(node: NodeCore, old: NodeCore | None) -> None:
    """`node` moved in the tree, from window `old`: its tree hears
    `window_changed`, if its window is another now."""
    if not NodeCore._window_listeners:
        return
    new = node.window
    if new is old:
        return
    # The nodes that listen, found before any handler runs: a handler may
    # change the tree.
    listening: list[Signal[[Node | None]]] = []
    stack = [node]
    while stack:
        current = stack.pop()
        signal = current._window_signal
        if signal is not None and len(signal):
            listening.append(signal)
        stack.extend(reversed(current._children))
        stack.extend(current._row_containers.values())
    for signal in listening:
        signal.emit(new)


def _write_member(
    info: CData,
    member: str,
    count: str | None,
    element: str | None,
    value: object,
    keep: list[object],
) -> None:
    if count is not None and element is not None:
        items = [_c(v) for v in cast("Iterable[object]", value)]
        array = ffi.new(f"{element}[]", items)
        keep.append(array)
        setattr(info, member, array)
        setattr(info, count, len(items))
        return
    setattr(info, member, _c(value))


def _c(value: object) -> object:
    """A value as cffi takes it into a struct."""
    to_c = getattr(value, "_c", None)
    if to_c is not None:
        return to_c()
    if isinstance(value, bool):
        return int(value)
    return value
