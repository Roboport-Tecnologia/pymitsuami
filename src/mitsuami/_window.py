"""The classes of kinds made by their own calls, and the containers'
shorthands, over the generated classes."""

from __future__ import annotations

from typing import Any, Unpack, override

from mitsuami.raw import ffi, lib

from ._core import KIND_CLASSES, utf8, verify_access
from ._enums import LayoutDirection, WindowCreateFlags, WindowSizing
from ._errors import check
from ._nodes import Container, ContainerOptions, Node, _Window, _WindowOptions
from ._values import Size

type CData = Any


class Window(_Window):
    """A window. It shows once made, with its `content`; `size` is the
    content's, in points, and `sizing` how that follows the content. When the user
    closes it, it's destroyed, unless `close_requested` has a handler,
    which then decides (to ask about unsaved work first, then `close()`).
    The app ends when its last window goes."""

    def __init__(
        self,
        title: str = "",
        /,
        content: Node | None = None,
        *,
        size: Size | tuple[float, float],
        sizing: WindowSizing = WindowSizing.FIXED,
        flags: WindowCreateFlags = WindowCreateFlags.NONE,
        **options: Unpack[_WindowOptions],
    ) -> None:
        instance = verify_access()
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
        self._values["title"] = title
        self._content: Node | None = None
        if content is not None:
            self.content = content
        self._configure(options)

    @property
    def content(self) -> Node | None:
        """What it shows. Set again, the old content is destroyed."""
        if self._content is not None and self._content.is_destroyed:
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


class Row(Container):
    """A container that lays its children out side by side, in the text's
    direction."""

    def __init__(self, *children: Node, **options: Unpack[ContainerOptions]) -> None:
        options.setdefault("direction", LayoutDirection.ROW)
        super().__init__(*children, **options)


KIND_CLASSES[lib.MIMI_NODE_KIND_WINDOW] = Window
