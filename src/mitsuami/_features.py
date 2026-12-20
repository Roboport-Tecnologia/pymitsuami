"""What node calls do beyond a property, hand-written.

The generator puts each call's members on the classes of the kinds the
call takes (`kinds=` on its node parameter, FEATURES in api_writer.py),
and they call these.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from mitsuami.raw import ffi, lib

from ._core import (
    HAND_WRITTEN_EVENTS,
    READERS,
    NodeCore,
    key,
    read_utf8,
    several,
    utf8,
)
from ._enums import A11yRole, FileDropFlags, Modality
from ._errors import check
from ._menus import MenuEntry, Shortcut, flatten, follow, item_count, item_id
from ._values import Point, Rect, Size

type CData = Any


@dataclass(frozen=True, slots=True)
class WindowFrame:
    """A window's restored frame: its content's size, and where the platform
    says it is (`has_position` false where it can't tell: Wayland, GTK)."""

    rect: Rect
    has_position: bool


def frame(node: NodeCore) -> Rect:
    rect: CData = ffi.new("MimiRect2Df *")
    check(lib.mimiGetNodeFrame(node.handle, rect), "mimiGetNodeFrame")
    return Rect._from_c(rect[0])


def visible_rect(node: NodeCore) -> Rect:
    rect: CData = ffi.new("MimiRect2Df *")
    check(lib.mimiGetVisibleRect(node.handle, rect), "mimiGetVisibleRect")
    return Rect._from_c(rect[0])


def set_debug_name(node: NodeCore, name: str | None) -> None:
    value = ffi.NULL if name is None else utf8(name)
    check(lib.mimiSetNodeDebugName(node.handle, value), "mimiSetNodeDebugName")
    node._values["debug_name"] = name


def set_range(node: NodeCore, minimum: float, maximum: float, step: float = 0) -> None:
    check(
        lib.mimiSetNumberRange(node.handle, minimum, maximum, step),
        "mimiSetNumberRange",
    )


def get_range(node: NodeCore) -> tuple[float, float, float]:
    low, high, step = ffi.new("double *"), ffi.new("double *"), ffi.new("double *")
    check(
        lib.mimiGetNumberRange(node.handle, ffi.NULL, low, high, step),
        "mimiGetNumberRange",
    )
    return float(low[0]), float(high[0]), float(step[0])


def set_a11y_role(node: NodeCore, role: A11yRole) -> None:
    check(lib.mimiSetA11yRole(node.handle, int(role)), "mimiSetA11yRole")


def get_a11y_role(node: NodeCore) -> A11yRole:
    role = ffi.new("MimiA11yRole *")
    check(lib.mimiGetA11yRole(node.handle, role), "mimiGetA11yRole")
    return A11yRole(int(role[0]))


def set_labelled_by(node: NodeCore, label: NodeCore | None) -> None:
    handle = ffi.NULL if label is None else label.handle
    check(lib.mimiSetA11yLabelledBy(node.handle, handle), "mimiSetA11yLabelledBy")


def get_labelled_by(node: NodeCore) -> NodeCore | None:
    label = ffi.new("MimiNode *")
    check(lib.mimiGetA11yLabelledBy(node.handle, label), "mimiGetA11yLabelledBy")
    return None if label[0] == ffi.NULL else NodeCore.from_handle(label[0])


def focus(node: NodeCore) -> None:
    check(lib.mimiFocusNode(node.handle), "mimiFocusNode")


def select_text(node: NodeCore, start: int, end: int) -> None:
    check(lib.mimiSelectText(node.handle, start, end), "mimiSelectText")


def set_tab_index(node: NodeCore, index: int) -> None:
    check(lib.mimiSetTabIndex(node.handle, index), "mimiSetTabIndex")
    node._values["tab_index"] = index


def scroll_into_view(node: NodeCore) -> None:
    check(lib.mimiScrollIntoView(node.handle), "mimiScrollIntoView")


def scroll_to(node: NodeCore, offset: Point | tuple[float, float]) -> None:
    check(lib.mimiScrollTo(node.handle, Point.of(offset)._c()), "mimiScrollTo")


def scroll_offset(node: NodeCore) -> Point:
    offset: CData = ffi.new("MimiOffset2Df *")
    check(lib.mimiGetScrollOffset(node.handle, offset), "mimiGetScrollOffset")
    return Point._from_c(offset[0])


def focused_node(window: NodeCore) -> NodeCore | None:
    focused: CData = ffi.new("MimiNode *")
    check(lib.mimiGetFocusedNode(window.handle, focused), "mimiGetFocusedNode")
    if focused[0] == ffi.NULL:
        return None
    return NodeCore.adopt(focused[0])


def set_suggestions(
    node: NodeCore, suggestions: Sequence[str | tuple[str, str]]
) -> None:
    suggestions = several(suggestions, "suggestions")
    titles = [s if isinstance(s, str) else s[0] for s in suggestions]
    details = [None if isinstance(s, str) else s[1] for s in suggestions]
    keep = [ffi.new("char[]", utf8(t)) for t in titles]
    keep += [ffi.new("char[]", utf8(d)) for d in details if d is not None]
    titles_c = ffi.new("const char *[]", keep[: len(titles)])
    rest = iter(keep[len(titles) :])
    details_c = ffi.new(
        "const char *[]", [ffi.NULL if d is None else next(rest) for d in details]
    )
    check(
        lib.mimiSetSuggestions(node.handle, len(titles), titles_c, details_c),
        "mimiSetSuggestions",
    )


def get_suggestions(node: NodeCore) -> tuple[str | tuple[str, str], ...]:
    count = ffi.new("uint32_t *")
    check(lib.mimiGetSuggestionCount(node.handle, count), "mimiGetSuggestionCount")
    out: list[str | tuple[str, str]] = []
    for index in range(count[0]):
        title = _suggestion_text(lib.mimiGetSuggestionTitle, node, index)
        detail = _suggestion_text(lib.mimiGetSuggestionDetail, node, index)
        out.append((title, detail) if detail else title)
    return tuple(out)


def _suggestion_text(
    call: Callable[[CData, int, int, CData, CData], int], node: NodeCore, index: int
) -> str:
    """A suggestion's title or detail, by the two-call idiom."""
    count = ffi.new("uint32_t *")
    check(call(node.handle, index, 0, count, ffi.NULL), "mimiGetSuggestion")
    buffer = ffi.new("char[]", max(count[0], 1))
    check(call(node.handle, index, count[0], count, buffer), "mimiGetSuggestion")
    return read_utf8(buffer)


def _pixels(
    width: int,
    height: int,
    rgba: bytes | bytearray | memoryview,
    scale: float,
    row_pitch: int,
) -> tuple[CData, CData]:
    """An image's pixels for the C API, and the buffer they point to, which
    must stay referenced until the call returns."""
    pitch = row_pitch or width * 4
    if len(rgba) < pitch * height:
        raise ValueError(f"{len(rgba)} bytes, for {height} rows of {pitch}")
    data = ffi.from_buffer(rgba)
    pixels = ffi.new(
        "MimiImagePixels *",
        {
            "type": lib.MIMI_TYPE_IMAGE_PIXELS,
            "width": width,
            "height": height,
            "rowPitch": pitch,
            "scale": scale,
            "data": data,
        },
    )
    return pixels, data


def set_pixels(
    node: NodeCore,
    width: int,
    height: int,
    rgba: bytes | bytearray | memoryview,
    scale: float,
    row_pitch: int,
) -> None:
    pixels, _data = _pixels(width, height, rgba, scale, row_pitch)
    check(lib.mimiSetImagePixels(node.handle, pixels), "mimiSetImagePixels")


def set_cursor_image(
    node: NodeCore,
    width: int,
    height: int,
    rgba: bytes | bytearray | memoryview,
    hotspot: Point,
    scale: float,
) -> None:
    pixels, _data = _pixels(width, height, rgba, scale, 0)
    spot = ffi.new("MimiOffset2Df *", hotspot._c())
    check(lib.mimiSetCursorImage(node.handle, pixels, spot[0]), "mimiSetCursorImage")


def set_vector_icon(node: NodeCore, path_data: str, view_box: Rect) -> None:
    box = ffi.new("MimiRect2Df *", view_box._c())
    check(lib.mimiSetVectorIcon(node.handle, utf8(path_data), box), "mimiSetVectorIcon")


def window_size(window: NodeCore) -> Size:
    size: CData = ffi.new("MimiExtent2Df *")
    check(lib.mimiGetWindowSize(window.handle, size), "mimiGetWindowSize")
    return Size._from_c(size[0])


def set_window_size(window: NodeCore, size: Size | tuple[float, float]) -> None:
    check(lib.mimiSetWindowSize(window.handle, Size.of(size)._c()), "mimiSetWindowSize")


def set_window_min_size(window: NodeCore, size: Size | tuple[float, float]) -> None:
    value = Size.of(size)
    check(lib.mimiSetWindowMinSize(window.handle, value._c()), "mimiSetWindowMinSize")
    window._values["min_size"] = value


def window_frame(window: NodeCore) -> WindowFrame:
    rect: CData = ffi.new("MimiRect2Df *")
    has_position: CData = ffi.new("MimiBool32 *")
    check(
        lib.mimiGetWindowFrame(window.handle, rect, has_position), "mimiGetWindowFrame"
    )
    return WindowFrame(Rect._from_c(rect[0]), bool(has_position[0]))


def restore_frame(window: NodeCore, frame: WindowFrame) -> None:
    check(
        lib.mimiSetWindowFrame(window.handle, frame.rect._c(), frame.has_position),
        "mimiSetWindowFrame",
    )


def present(window: NodeCore) -> None:
    check(lib.mimiPresentWindow(window.handle), "mimiPresentWindow")


def center(window: NodeCore) -> None:
    check(lib.mimiCenterWindow(window.handle), "mimiCenterWindow")


def set_modal(window: NodeCore, owner: NodeCore | None, modality: Modality) -> None:
    handle = ffi.NULL if owner is None else owner.handle
    check(
        lib.mimiSetWindowModal(window.handle, handle, int(modality)),
        "mimiSetWindowModal",
    )


# ── Keys and file drops: events a call turns on ─────────────────────────────


def set_keys(node: NodeCore, keys: Sequence[Shortcut]) -> None:
    shortcuts = tuple(keys)
    array = (
        ffi.new("MimiShortcut[]", [k._c() for k in shortcuts])
        if shortcuts
        else ffi.NULL
    )
    check(lib.mimiSetKeys(node.handle, len(shortcuts), array), "mimiSetKeys")


def get_keys(node: NodeCore) -> tuple[Shortcut, ...]:
    count = ffi.new("uint32_t *")
    check(lib.mimiGetKeys(node.handle, 0, count, ffi.NULL), "mimiGetKeys")
    keys = ffi.new("MimiShortcut[]", count[0])
    check(lib.mimiGetKeys(node.handle, count[0], count, keys), "mimiGetKeys")
    return tuple(Shortcut._from_c(keys[i]) for i in range(count[0]))


def _key_pressed(node: NodeCore, event: CData) -> None:
    (index,) = READERS[event.type](event)
    assert isinstance(index, int)
    keys = get_keys(node)
    signal = node._signals.get("key_pressed")
    if signal is not None and index < len(keys):
        signal.emit(keys[index])


def accept_files(
    node: NodeCore, flags: FileDropFlags, extensions: Sequence[str]
) -> None:
    keep = [ffi.new("char[]", utf8(e)) for e in several(extensions, "extensions")]
    names = ffi.new("const char *[]", keep) if keep else ffi.NULL
    info = ffi.new(
        "MimiFileDropInfo *",
        {
            "type": lib.MIMI_TYPE_FILE_DROP_INFO,
            "flags": int(flags),
            "extensionCount": len(keep),
            "extensions": names,
        },
    )
    check(lib.mimiSetFileDrop(node.handle, info), "mimiSetFileDrop")


def refuse_files(node: NodeCore) -> None:
    check(lib.mimiSetFileDrop(node.handle, ffi.NULL), "mimiSetFileDrop")


def _emit(name: str) -> Callable[[NodeCore, CData], None]:
    """A hand-written event's handler that gives its values to the node's
    signal of that name."""

    def handle(node: NodeCore, event: CData) -> None:
        signal = node._signals.get(name)
        if signal is not None:
            signal.emit(*READERS[event.type](event))

    return handle


HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_KEY_PRESSED] = _key_pressed
HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_FILES_DROPPED] = _emit("files_dropped")
HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_FILE_DROP_HOVER_CHANGED] = _emit(
    "file_drop_hover_changed"
)


# ── Drawn views ─────────────────────────────────────────────────────────────


def set_drawn_size(node: NodeCore, size: Size | tuple[float, float]) -> None:
    check(lib.mimiSetDrawnSize(node.handle, Size.of(size)._c()), "mimiSetDrawnSize")


def redraw(node: NodeCore) -> None:
    check(lib.mimiRedraw(node.handle), "mimiRedraw")


# ── A sidebar's sections ────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class SidebarItem:
    """A sidebar's item: its title, an icon from the platform's own set, and
    a second line under the title."""

    title: str
    icon: str | None = None
    subtitle: str | None = None
    menu: Sequence[MenuEntry] = ()
    """Its context menu, shown the platform's way on the item."""


@dataclass(frozen=True, slots=True)
class SidebarSection:
    title: str
    items: Sequence[SidebarItem] = ()


def sidebar_item_id(node: NodeCore, item: str, title: str) -> int | None:
    """The id of the item with `title` in the menu of the sidebar's item
    titled `item`: ids count on across the items' menus, as they're sent."""
    sections = node._values.get("sections", ())
    assert isinstance(sections, tuple)
    first_id = 1
    for section in sections:
        assert isinstance(section, SidebarSection)
        for entry in section.items:
            if entry.title == item:
                return item_id(entry.menu, title, first_id)
            first_id += item_count(entry.menu)
    return None


def set_sidebar_sections(node: NodeCore, sections: Sequence[SidebarSection]) -> None:
    keep: list[object] = []

    def text(value: str | None) -> object:
        if value is None:
            return ffi.NULL
        c = ffi.new("char[]", utf8(value))
        keep.append(c)
        return c

    # Items' menus: their ids are unique across the sidebar's items, and
    # their choices come as MIMI_MENU_TARGET_SIDEBAR_ITEM.
    actions: dict[int, Callable[[], object]] = {}

    def item_c(item: SidebarItem) -> dict[str, object]:
        c: dict[str, object] = {
            "type": lib.MIMI_TYPE_SIDEBAR_ITEM,
            "title": text(item.title),
            "icon": text(item.icon),
            "subtitle": text(item.subtitle),
        }
        if item.menu:
            entries, item_actions, strings = flatten(item.menu, len(actions) + 1)
            keep.extend(strings)
            actions.update(item_actions)
            array = ffi.new("MimiMenuItem[]", entries)
            keep.append(array)
            c |= {"menuItemCount": len(entries), "menuItems": array}
        return c

    sections_c = []
    for section in sections:
        items = (
            ffi.new("MimiSidebarItem[]", [item_c(item) for item in section.items])
            if section.items
            else ffi.NULL
        )
        keep.append(items)
        sections_c.append(
            {
                "type": lib.MIMI_TYPE_SIDEBAR_SECTION,
                "title": text(section.title),
                "itemCount": len(section.items),
                "items": items,
            }
        )
    array = ffi.new("MimiSidebarSection[]", sections_c) if sections_c else ffi.NULL
    check(
        lib.mimiSetSidebarSections(node.handle, len(sections_c), array),
        "mimiSetSidebarSections",
    )
    node._values["sections"] = tuple(sections)
    menus = node._values.setdefault("_menu_actions", {})
    assert isinstance(menus, dict)
    menus[int(lib.MIMI_MENU_TARGET_SIDEBAR_ITEM)] = actions
    # Items' menus with functions in them follow what those read: the
    # sections are sent again when one changes.
    follow(
        (key(node.handle), int(lib.MIMI_MENU_TARGET_SIDEBAR_ITEM)),
        lambda: [item.menu for section in sections for item in section.items],
        lambda owner: set_sidebar_sections(owner, sections),
        node,
    )
