"""The classes of kinds made by their own calls, and the containers'
shorthands, over the generated classes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Unpack, cast, override

from mitsuami.raw import ffi, lib

from ._core import KIND_CLASSES, NodeCore, utf8, verify_access
from ._enums import LayoutDirection, ScrollAxes, WindowCreateFlags, WindowSizing
from ._errors import check
from ._menus import MenuEntry, set_menu_bar
from ._nodes import (
    Container,
    ContainerOptions,
    Node,
    _ScrollView,
    _ScrollViewOptions,
    _Window,
    _WindowOptions,
)
from ._values import LengthLike, Size, Track

type CData = Any


class Window(_Window):
    """A window. It shows once made, with its `content`; `size` is the
    content's, in points, and `sizing` how that follows the content. By
    default it's the library's 480 wide (a width of 0) and as high as its
    content; with a height given, it's that size. When the user
    closes it, it's destroyed, unless `close_requested` has a handler,
    which then decides (to ask about unsaved work first, then `close()`).
    The app ends when its last window goes."""

    def __init__(
        self,
        title: str = "",
        /,
        content: Node | None = None,
        *,
        size: Size | tuple[float, float] = (0, 0),
        sizing: WindowSizing | None = None,
        flags: WindowCreateFlags = WindowCreateFlags.NONE,
        **options: Unpack[_WindowOptions],
    ) -> None:
        instance = verify_access()
        if sizing is None:
            # The library's default fits the content's height, and a zeroed
            # width is 480: Rust's default window. A height given is kept.
            sizing = (
                WindowSizing.FIXED
                if Size.of(size).height
                else WindowSizing.FIT_CONTENT_HEIGHT
            )
        title_c = ffi.new("char[]", utf8(title))
        info = ffi.new(
            "MimiWindowCreateInfo *",
            {
                "type": lib.MIMI_TYPE_WINDOW_CREATE_INFO,
                "flags": int(flags),
                "title": title_c,
                "size": Size.of(size)._c(),
                "sizing": int(sizing),
            },
        )
        window = ffi.new("MimiNode *")
        check(lib.mimiCreateWindow(instance, info, window), "mimiCreateWindow")
        super().__init__(window[0])
        self._content = None
        if content is not None:
            self.content = content
        self._configure(options)

    _content: Node | None = None

    @property
    def content(self) -> Node | None:
        """What it shows. Set again, the old content is destroyed, unless
        it was moved elsewhere meanwhile."""
        content = self._content
        if content is not None and (content.is_destroyed or content.parent is not self):
            self._content = None
        return self._content

    @content.setter
    def content(self, value: Node | None) -> None:
        old = self.content
        if value is old:
            return
        if old is not None:
            old.destroy()
        if value is not None:
            self._insert_child(0, value)
        self._content = value

    def set_menu_bar(self, entries: Sequence[MenuEntry]) -> None:
        """Its own menus, beside the app's: the top-level submenus of
        `entries`, in this window."""
        set_menu_bar(entries, self)

    def close(self) -> None:
        """Closes it now, without `close_requested`."""
        self.destroy()

    @override
    def _dispatch(self, event: CData) -> None:
        super()._dispatch(event)
        if event.type == lib.MIMI_TYPE_EVENT_DATA_WINDOW_CLOSE_REQUESTED and not len(
            self.close_requested
        ):
            self.destroy()


class Column(Container):
    """A container that lays its children out top to bottom."""

    def __init__(self, *children: Node, **options: Unpack[ContainerOptions]) -> None:
        options.setdefault("direction", LayoutDirection.COLUMN)
        super().__init__(*children, **options)


class Grid(Container):
    """A container that lays its children out in a grid: its `columns` and
    `rows` are tracks (a length, `Track.fr()`, `Track.max_content()`); a
    child goes in the next free cell, or where its `grid_row` and
    `grid_column` say."""

    def __init__(
        self,
        *children: Node,
        columns: Sequence[Track | LengthLike] = (),
        rows: Sequence[Track | LengthLike] = (),
        **options: Unpack[ContainerOptions],
    ) -> None:
        if columns:
            options.setdefault("grid_columns", columns)
        if rows:
            options.setdefault("grid_rows", rows)
        super().__init__(*children, **options)


class Row(Container):
    """A container that lays its children out side by side, in the text's
    direction."""

    def __init__(self, *children: Node, **options: Unpack[ContainerOptions]) -> None:
        options.setdefault("direction", LayoutDirection.ROW)
        super().__init__(*children, **options)


class ScrollView(_ScrollView):
    """A view that scrolls its content, a container the library makes with
    it: what's added to the scroll view goes there."""

    def __init__(
        self,
        *children: Node,
        **options: Unpack[_ScrollViewOptions],
    ) -> None:
        # Its axes are its create call's; the property changes them after.
        axes = options.pop("axes", ScrollAxes.VERTICAL)
        instance = verify_access()
        info = ffi.new(
            "MimiScrollViewCreateInfo *",
            {"type": lib.MIMI_TYPE_SCROLL_VIEW_CREATE_INFO, "axes": int(axes)},
        )
        view = ffi.new("MimiNode *")
        content = ffi.new("MimiNode *")
        check(
            lib.mimiCreateScrollView(instance, info, view, content),
            "mimiCreateScrollView",
        )
        super().__init__(view[0])
        self._content = cast(Container, NodeCore.adopt(content[0]))
        self._took(self._content)
        self._add_children(children)
        self._configure(options)

    _content: Container | None = None

    @property
    def content(self) -> Container:
        """The container it scrolls."""
        if self._content is None:
            raise RuntimeError("a scroll view the library made has no content here")
        return self._content

    @override
    def _child_host(self) -> NodeCore:
        return self.content


KIND_CLASSES[lib.MIMI_NODE_KIND_WINDOW] = Window
KIND_CLASSES[lib.MIMI_NODE_KIND_SCROLL_VIEW] = ScrollView
