"""The app's state and what every node class stands on.

The generated classes (_nodes.py) give each kind its properties and
events; this is how they reach the C API: the live nodes by handle, the
property setters, the signals, children, layout and the event dispatch.
"""

from __future__ import annotations

import os
import sys
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Final, cast, override

from mitsuami.raw import ffi, lib

from ._enums import Toolkit
from ._errors import check
from ._signal import Signal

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


class NodeCore:
    """A node of mitsuami's tree: what every node class shares."""

    # Each class's events: the structure type to the signal's name.
    _EVENTS: ClassVar[Mapping[int, str]] = dict[int, str]()

    # The properties events report (reports= in the registry): the structure
    # type to the value's index among the event's and the property's name.
    _FOLLOWS: ClassVar[Mapping[int, tuple[int, str]]] = dict[int, tuple[int, str]]()

    # The nodes alive, by handle: events find their node here, and it keeps
    # them, and their handlers, alive as long as the tree has them.
    _live: ClassVar[dict[int, NodeCore]] = {}

    # How many nodes have `window_changed` handlers: while none do, moving a
    # node costs no walk of its tree.
    _window_listeners: ClassVar[int] = 0

    def __init__(self, handle: CData) -> None:
        self._handle = handle
        self._values: dict[str, object] = {}
        self._layout: dict[str, object] = {}
        self._signals: dict[str, Signal[...]] = {}
        self._parent: NodeCore | None = None
        self._children: list[NodeCore] = []
        self._destroyed = False
        self._destroyed_signal: Signal[[]] = Signal()
        self._window_signal: Signal[[Node | None]] | None = None
        self._native_tweak: Callable[[int], object] | None = None
        NodeCore._live[key(handle)] = self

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
        node: NodeCore = self
        while node._parent is not None:
            node = node._parent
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
                NodeCore._window_listeners += 1 if on else -1

            self._window_signal = Signal(count)
        return self._window_signal

    def set_native_tweak(
        self, toolkit: Toolkit, tweak: Callable[[int], object] | None
    ) -> None:
        """Runs `tweak` on its native object, for a setting only that
        toolkit has, when the library is `toolkit`'s; on another it does
        nothing, so an app gives one per toolkit. None takes it away.

        `tweak` gets the object's address: an `NSView *` (AppKit), a WinUI
        element's `IInspectable *`, a `GtkWidget *`, a `QQuickItem *` (Qt).
        Wrap it with the toolkit's own binding (`objc.objc_object(
        c_void_p=address)`, `shiboken6.wrapInstance(address, QQuickItem)`)
        or call the toolkit through ctypes. It runs after the node's
        properties are set and again when they change, so what it sets
        wins: keep it idempotent. It may make no mitsuami calls. An
        exception in it ends the app, as a handler's does.

        It needs the toolkit's native extension: `run(...,
        extensions=[mi.native_extension()])`."""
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
        self._destroyed = True
        for child in self._children:
            child._mark_destroyed()

    @override
    def __repr__(self) -> str:
        return f"{type(self).__name__}({key(self._handle)})"

    @staticmethod
    def from_handle(handle: CData) -> Node | None:
        """The node behind a handle, if it's alive."""
        return cast("Node | None", NodeCore._live.get(key(handle)))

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
        NodeCore.__init__(node, handle)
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

    def _set(
        self,
        name: str,
        value: object,
        default: object,
        apply: Callable[[], int],
        function: str,
    ) -> None:
        # A set equal to what's known is skipped; while the platform picks
        # the value, the first set always goes.
        if self._values.get(name, default) == value:
            return
        check(apply(), function)
        self._values[name] = value

    def _set_text(self, name: str, prop: int, value: str, default: object) -> None:
        text = utf8(value)
        self._set(
            name,
            value,
            default,
            lambda: lib.mimiSetTextProperty(self._handle, prop, text),
            "mimiSetTextProperty",
        )

    def _set_path(
        self, name: str, prop: int, value: str | os.PathLike[str], default: object
    ) -> None:
        data = path_bytes(value)
        self._set(
            name,
            Path(value),
            default,
            lambda: lib.mimiSetTextProperty(self._handle, prop, data),
            "mimiSetTextProperty",
        )

    def _set_bool(self, name: str, prop: int, value: bool, default: object) -> None:
        self._set(
            name,
            bool(value),
            default,
            lambda: lib.mimiSetBoolProperty(self._handle, prop, bool(value)),
            "mimiSetBoolProperty",
        )

    def _set_number(self, name: str, prop: int, value: float, default: object) -> None:
        self._set(
            name,
            float(value),
            default,
            lambda: lib.mimiSetNumberProperty(self._handle, prop, value),
            "mimiSetNumberProperty",
        )

    def _set_index(self, name: str, prop: int, value: int, default: object) -> None:
        self._set(
            name,
            int(value),
            default,
            lambda: lib.mimiSetIndexProperty(self._handle, prop, value),
            "mimiSetIndexProperty",
        )

    def _set_enum(self, name: str, prop: int, value: int, default: object) -> None:
        self._set(
            name,
            value,
            default,
            lambda: lib.mimiSetEnumProperty(self._handle, prop, int(value)),
            "mimiSetEnumProperty",
        )

    def _set_color(self, name: str, prop: int, value: Any, default: object) -> None:
        self._set(
            name,
            value,
            default,
            lambda: lib.mimiSetColorProperty(self._handle, prop, value._c()),
            "mimiSetColorProperty",
        )

    def _set_strings(
        self, name: str, prop: int, value: Sequence[str], default: object
    ) -> None:
        values = tuple(value)
        # Kept referenced until the call returns.
        strings = [ffi.new("char[]", utf8(s)) for s in values]
        array = ffi.new("const char *[]", strings)

        def apply() -> int:
            return int(
                lib.mimiSetStringsProperty(self._handle, prop, len(values), array)
            )

        self._set(name, values, default, apply, "mimiSetStringsProperty")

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
        name = type(self)._EVENTS.get(event.type)
        if name is None:
            handler = HAND_WRITTEN_EVENTS.get(event.type)
            if handler is not None:
                handler(self, event)
            else:
                self._dispatch_more(event)
            return
        values = READERS[event.type](event)
        follow = type(self)._FOLLOWS.get(event.type)
        if follow is not None:
            # What the user did is the property's value now.
            self._values[follow[1]] = values[follow[0]]
        signal = self._signals.get(name)
        if signal is not None and len(signal):
            signal.emit(*values)

    def _dispatch_more(self, event: CData) -> None:
        """A subclass's own events, that the generated dispatch leaves."""

    def _on_destroyed(self) -> None:
        self._destroyed = True
        if NodeCore._live.pop(key(self._handle), None) is None:
            return
        if self._parent is not None and self in self._parent._children:
            self._parent._children.remove(self)
        self._parent = None
        self._children.clear()
        if self._window_signal is not None and len(self._window_signal):
            NodeCore._window_listeners -= 1
        self._window_signal = None
        self._destroyed_signal.emit()

    @staticmethod
    def forget_all() -> None:
        """The app ended: every node left goes."""
        for node in list(NodeCore._live.values()):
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
        for child in children:
            host._took(child, notify=False)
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
        _moved(child, window)

    def _took(self, child: NodeCore, *, notify: bool = True) -> None:
        """A child the library put in it, or a call above did."""
        window = _window_of(child) if notify else None
        if child._parent is not None:
            child._parent._children.remove(child)
        self._children.append(child)
        child._parent = self
        if notify:
            _moved(child, window)

    def _clear_children(self) -> None:
        for child in list(self._child_host()._children):
            child.destroy()

    def _iter_children(self) -> Iterator[NodeCore]:
        return iter(tuple(self._child_host()._children))

    # ── Layout ──────────────────────────────────────────────────────────────

    def _layout_get(self, name: str, default: object) -> object:
        return self._layout.get(name, default)

    def _layout_set(self, name: str, value: object) -> None:
        """Sets one of MimiLayoutInfo's members, with those that share its
        mask bit, as they were last set."""
        bit = LAYOUT_MEMBERS[name][1]
        info = ffi.new(
            "MimiLayoutInfo *", {"type": lib.MIMI_TYPE_LAYOUT_INFO, "mask": bit}
        )
        keep: list[object] = []
        old = self._layout.get(name, PLATFORM)
        self._layout[name] = value
        for other, (member, other_bit, count, element) in LAYOUT_MEMBERS.items():
            if other_bit != bit or other not in self._layout:
                continue
            _write_member(info, member, count, element, self._layout[other], keep)
        try:
            check(lib.mimiSetLayout(self._handle, info), "mimiSetLayout")
        except BaseException:
            # A value the library refuses isn't kept.
            if old is PLATFORM:
                del self._layout[name]
            else:
                self._layout[name] = old
            raise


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
