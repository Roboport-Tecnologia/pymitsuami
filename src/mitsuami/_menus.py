"""Menus and shortcuts: context menus, button menus and menu bars, each
item with an action, and the keys a node takes.

A menu goes to the library flat (MimiMenuItem: a submenu is its begin, its
items and its end), each item with an id; choosing one sends
MENU_ITEM_CHOSEN with that id, and its action runs. A menu built as it
opens answers MENU_OPENING with mimiSetMenu before the callback returns.
"""

from __future__ import annotations

import os
import weakref
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, cast

from mitsuami.raw import ffi, lib

from ._core import (
    APP,
    HAND_WRITTEN_EVENTS,
    MENU_BUILDS,
    READERS,
    NodeCore,
    key,
    path_bytes,
    utf8,
    verify_access,
)
from ._enums import (
    Key,
    MenuCheck,
    MenuItemKind,
    MenuRole,
    MenuTarget,
    ShortcutModifierFlags,
)
from ._errors import check
from ._signal import ran

type CData = Any


@dataclass(frozen=True, slots=True)
class Shortcut:
    """A key with modifiers: `Shortcut("s", PRIMARY)` is Command-S on macOS
    and Control-S elsewhere. A one-character string is that character;
    otherwise a `Key`."""

    key: Key | str
    modifiers: ShortcutModifierFlags = ShortcutModifierFlags.NONE
    number: int = 0
    """A function key's number: F2's is 2."""

    @staticmethod
    def function(
        number: int, modifiers: ShortcutModifierFlags = ShortcutModifierFlags.NONE
    ) -> Shortcut:
        """A function key: `Shortcut.function(2)` is F2."""
        return Shortcut(Key.FUNCTION, modifiers, number)

    def _c(self) -> dict[str, object]:
        if isinstance(self.key, str):
            if len(self.key) != 1:
                raise ValueError(f"a shortcut's character is one: {self.key!r}")
            return {
                "key": int(Key.CHARACTER),
                "character": ord(self.key),
                "modifiers": int(self.modifiers),
            }
        # A function key's number goes where a character's would.
        number = self.number if self.key == Key.FUNCTION else 0
        return {
            "key": int(self.key),
            "character": number,
            "modifiers": int(self.modifiers),
        }

    @staticmethod
    def _from_c(c: CData) -> Shortcut:
        key = Key(c.key)
        modifiers = ShortcutModifierFlags(c.modifiers)
        if key == Key.CHARACTER:
            return Shortcut(chr(c.character), modifiers)
        number = int(c.character) if key == Key.FUNCTION else 0
        return Shortcut(key, modifiers, number)


type Live[T] = T | Callable[[], T]
"""A value, or a function that gives it: read each time the menu is sent,
so the menu follows what the function reads (`refresh_menus`)."""


def read[T](value: Live[T]) -> T:
    """A live value's value now."""
    return cast("T", value() if callable(value) else value)


@dataclass(frozen=True, slots=True)
class MenuItem:
    """An item: choosing it calls `action`. Its title, mark, enabled state
    and visibility may each be a function, read whenever the menu is sent:
    the menu then follows what it reads, as `refresh_menus` says."""

    title: Live[str]
    action: Callable[[], object] | None = None
    shortcut: Shortcut | None = None
    checked: Live[bool] | None = None
    """A checkbox's mark: on or off."""
    radio: Live[bool] | None = None
    """A radio item's mark, for one of a group: on or off."""
    role: MenuRole = MenuRole.NONE
    """An item every app has (About, Settings, Quit), which a platform may
    move to a place of its own (macOS' app menu). Menu bars only."""
    enabled: Live[bool] = True
    visible: Live[bool] = True
    """False leaves it out of the menu."""

    def _check(self) -> MenuCheck:
        if self.checked is not None:
            return (
                MenuCheck.CHECKBOX_ON if read(self.checked) else MenuCheck.CHECKBOX_OFF
            )
        if self.radio is not None:
            return MenuCheck.RADIO_ON if read(self.radio) else MenuCheck.RADIO_OFF
        return MenuCheck.NONE


@dataclass(frozen=True, slots=True)
class MenuSeparator:
    """A line between groups of items."""


@dataclass(frozen=True, slots=True)
class Submenu:
    """A submenu: its title, and its items, which may be a function giving
    them (a recent files' menu), read whenever the menu is sent."""

    title: Live[str]
    items: Live[Sequence[MenuEntry]] = field(default_factory=tuple)
    visible: Live[bool] = True


type MenuEntry = MenuItem | MenuSeparator | Submenu

SEPARATOR: Final = MenuSeparator()


# A menu read now: what's sent, to compare with what was sent last.
type _Row = tuple[object, ...]


def _rows(entries: Sequence[MenuEntry]) -> list[tuple[_Row, MenuItem | None]]:
    """The menu as it reads now, flat, each item's row with its item: what's
    sent and compared. Items not visible are left out."""
    rows: list[tuple[_Row, MenuItem | None]] = []

    def walk(level: Sequence[MenuEntry]) -> None:
        for entry in level:
            if isinstance(entry, MenuSeparator):
                rows.append((("separator",), None))
            elif isinstance(entry, Submenu):
                if not read(entry.visible):
                    continue
                rows.append((("begin", read(entry.title)), None))
                walk(read(entry.items))
                rows.append((("end",), None))
            elif read(entry.visible):
                row = (
                    "item",
                    read(entry.title),
                    entry._check(),
                    entry.role,
                    entry.shortcut,
                    bool(read(entry.enabled)),
                )
                rows.append((row, entry))

    walk(entries)
    return rows


def item_count(entries: Sequence[MenuEntry]) -> int:
    """How many ids its items take, as `flatten` counts them."""
    return sum(1 for row, _ in _rows(entries) if row[0] == "item")


def item_id(entries: Sequence[MenuEntry], title: str, first_id: int = 1) -> int | None:
    """The id `flatten` gives the item with a title, as the menu reads now;
    None if it has none: what a test chooses an item by."""
    next_id = first_id
    for row, _ in _rows(entries):
        if row[0] == "item":
            if row[1] == title:
                return next_id
            next_id += 1
    return None


def _live(entries: Sequence[MenuEntry]) -> bool:
    """Whether anything in a menu is a function: then it's read again."""
    for entry in entries:
        if isinstance(entry, Submenu):
            if (
                callable(entry.items)
                or callable(entry.title)
                or callable(entry.visible)
            ):
                return True
            if _live(entry.items):
                return True
        elif isinstance(entry, MenuItem):
            fields = (
                entry.title,
                entry.checked,
                entry.radio,
                entry.enabled,
                entry.visible,
            )
            if any(callable(f) for f in fields):
                return True
    return False


def flatten(
    entries: Sequence[MenuEntry], first_id: int = 1
) -> tuple[list[dict[str, object]], dict[int, Callable[[], object]], list[object]]:
    """The C items as the menu reads now, the actions by id (counted from
    `first_id`, by position, so they stay while the menu's shape does), and
    the strings to keep referenced."""
    items: list[dict[str, object]] = []
    actions: dict[int, Callable[[], object]] = {}
    keep: list[object] = []

    def text(value: str) -> object:
        c = ffi.new("char[]", utf8(value))
        keep.append(c)
        return c

    for row, item in _rows(entries):
        base: dict[str, object] = {"type": lib.MIMI_TYPE_MENU_ITEM}
        if row[0] == "separator":
            items.append({**base, "kind": int(MenuItemKind.SEPARATOR)})
        elif row[0] == "begin":
            title = row[1]
            assert isinstance(title, str)
            items.append(
                {**base, "kind": int(MenuItemKind.SUBMENU_BEGIN), "title": text(title)}
            )
        elif row[0] == "end":
            items.append({**base, "kind": int(MenuItemKind.SUBMENU_END)})
        else:
            assert item is not None
            _, title, mark, role, shortcut, enabled = row
            assert isinstance(title, str)
            assert isinstance(shortcut, Shortcut | None)
            item_id = first_id + len(actions)
            # Ids count every item, with an action or not.
            actions[item_id] = item.action or _nothing
            items.append(
                {
                    **base,
                    "kind": int(MenuItemKind.ITEM),
                    "title": text(title),
                    "id": item_id,
                    "check": int(cast(MenuCheck, mark)),
                    "role": int(cast(MenuRole, role)),
                    "shortcut": shortcut._c() if shortcut else {},
                    "disabled": not enabled,
                }
            )
    return items, actions, keep


# ── Following state ─────────────────────────────────────────────────────────


@dataclass
class _Followed:
    """A menu with functions in it, sent again when what they read changes."""

    read: Callable[[], object]
    resend: Callable[[Any], None]
    # The node it's on, weakly: a loose node with a menu must still go
    # when the app drops it. None for the app's own menus.
    owner: weakref.ref[NodeCore] | None
    sent: object


# The menus that follow state, by node (0: the app) and menu.
_followed: dict[tuple[int, int], _Followed] = {}


def follow(
    key: tuple[int, int],
    menus: Callable[[], Sequence[Sequence[MenuEntry]]],
    resend: Callable[[Any], None],
    owner: NodeCore | None = None,
) -> None:
    """Follows a menu just sent, if it has functions in it: `menus` gives its
    entries (a sidebar's, one per item), `resend` sends it again, given
    `owner`, the node it's on. Neither may hold that node: it's held
    weakly, and the menu stops being followed when it goes."""
    current = menus()
    if not any(_live(entries) for entries in current):
        _followed.pop(key, None)
        return

    def snapshot() -> object:
        return tuple(tuple(row for row, _ in _rows(e)) for e in menus())

    ref = None if owner is None else weakref.ref(owner)
    _followed[key] = _Followed(snapshot, resend, ref, snapshot())


def unfollow(key: tuple[int, int]) -> None:
    _followed.pop(key, None)


def refresh_menus() -> None:
    """Reads every menu with functions in it again, and sends again those
    that changed: what a menu follows. It runs once the turn is over after
    each event the app's code handled (a click, a timer, a posted function)
    and each value the user changed, so call it only for a change made
    elsewhere, or to have it now."""
    for followed_key, followed in list(_followed.items()):
        node = None if followed.owner is None else followed.owner()
        if followed.owner is not None and (node is None or node.is_destroyed):
            _followed.pop(followed_key, None)
            continue
        now = followed.read()
        if now != followed.sent:
            followed.sent = now
            followed.resend(node)


# Whether a reading is posted and hasn't come yet: one serves the turn.
_refresh_waits = False


def refresh_soon() -> None:
    """Reads the menus again once this turn is over. Not at once: a page a
    handler destroys is gone, but its `destroyed`, where the app lets go of
    it, comes after the handler, and a menu that reads the page would fail
    in between."""
    global _refresh_waits
    if _refresh_waits or not _followed or APP.instance == ffi.NULL:
        return
    handle = APP.keep(refresh_posted)
    if lib.mimiPostCallback(APP.instance, lib.pymimi_cb_mimiPostedCallback, handle) < 0:
        APP.release(handle)  # The app is ending: no menu to show.
        return
    _refresh_waits = True


def refresh_posted() -> None:
    """The reading `refresh_soon` posted."""
    global _refresh_waits
    _refresh_waits = False
    refresh_menus()


def _nothing() -> None:
    pass


def _items(
    entries: Sequence[MenuEntry],
) -> tuple[int, CData, dict[int, Callable[[], object]], list[object]]:
    items, actions, keep = flatten(entries)
    array = ffi.new("MimiMenuItem[]", items) if items else ffi.NULL
    return len(items), array, actions, keep


# ── A node's menus ──────────────────────────────────────────────────────────


# A node's actions, by menu and item id: what MENU_ITEM_CHOSEN runs.
def _actions(node: NodeCore) -> dict[int, dict[int, Callable[[], object]]]:
    actions = node._values.setdefault("_menu_actions", {})
    return cast("dict[int, dict[int, Callable[[], object]]]", actions)


def _entries(node: NodeCore) -> dict[int, tuple[MenuEntry, ...]]:
    entries = node._values.setdefault("_menu_entries", {})
    return cast("dict[int, tuple[MenuEntry, ...]]", entries)


def node_item_id(node: NodeCore, target: MenuTarget, title: str) -> int | None:
    """The id of a node's menu's item with a title: a menu built as it
    opens is built to find it."""
    builders = node._values.get("_menu_builders", {})
    assert isinstance(builders, dict)
    builder = builders.get(int(target))
    entries = builder() if builder is not None else menu_of(node, target)
    return item_id(entries, title)


def menu_of(node: NodeCore, target: MenuTarget) -> tuple[MenuEntry, ...]:
    """The menu last set on a node for `target`; none before."""
    return _entries(node).get(int(target), ())


def set_menu(
    node: NodeCore,
    entries: Sequence[MenuEntry],
    target: MenuTarget,
    *,
    built: bool = False,
) -> None:
    count, array, actions, _keep = _items(entries)
    check(lib.mimiSetMenu(node.handle, int(target), count, array), "mimiSetMenu")
    _actions(node)[int(target)] = actions
    followed = (key(node.handle), int(target))
    if built:
        # A built menu reads its functions each time it opens.
        unfollow(followed)
        return
    _entries(node)[int(target)] = tuple(entries)
    follow(
        followed,
        lambda: [entries],
        lambda owner: set_menu(owner, entries, target),
        node,
    )


def build_menu(
    node: NodeCore,
    builder: Callable[[], Sequence[MenuEntry]] | None,
    target: MenuTarget,
) -> None:
    prop = MENU_BUILDS[int(target)]
    check(
        lib.mimiSetBoolProperty(node.handle, prop, builder is not None),
        "mimiSetBoolProperty",
    )
    builders = node._values.setdefault("_menu_builders", {})
    assert isinstance(builders, dict)
    if builder is None:
        builders.pop(int(target), None)
    else:
        builders[int(target)] = builder


def _chosen(node: NodeCore, event: CData) -> None:
    menu, item_id = READERS[event.type](event)
    assert isinstance(menu, int)
    assert isinstance(item_id, int)
    action = _actions(node).get(menu, {}).get(item_id)
    if action is not None:
        ran()
        action()


def _opening(node: NodeCore, event: CData) -> None:
    (menu,) = READERS[event.type](event)
    assert isinstance(menu, int)
    builders = node._values.get("_menu_builders", {})
    assert isinstance(builders, dict)
    builder = builders.get(menu)
    if builder is not None:
        ran()
        # The answer: the menu set now is the one shown.
        set_menu(node, builder(), MenuTarget(menu), built=True)


HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_MENU_ITEM_CHOSEN] = _chosen
HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_MENU_OPENING] = _opening


# ── Menu bars ───────────────────────────────────────────────────────────────

# The app's own menu bar's and the tray's actions, by menu: their choices
# come with no node.
_app_menus: dict[int, dict[int, Callable[[], object]]] = {}

# The menus no node has, as last set, by owner (0: the app; else the
# window whose own menu bar it is) and menu: what a test finds an item in.
_global_entries: dict[tuple[int, int], tuple[MenuEntry, ...]] = {}


def global_item_id(target: MenuTarget, title: str) -> int | None:
    """The id of the item with a title in the menu bar or the tray: the
    app's own first, then the windows' own, as MIMI_ROP_testing looks."""
    for owner, menu in sorted(_global_entries):
        if menu == int(target):
            found = item_id(_global_entries[(owner, menu)], title)
            if found is not None:
                return found
    return None


def set_menu_bar(entries: Sequence[MenuEntry], window: NodeCore | None = None) -> None:
    """The app's menu bar (macOS', at the top of the screen, and every
    window's elsewhere unless it has its own), or a window's own: its menus
    are the top-level submenus of `entries`."""
    instance = verify_access()
    count, array, actions, _keep = _items(entries)
    handle = ffi.NULL if window is None else window.handle
    check(lib.mimiSetMenuBar(instance, handle, count, array), "mimiSetMenuBar")
    if window is None:
        _app_menus[int(MenuTarget.MENU_BAR)] = actions
    else:
        _actions(window)[int(MenuTarget.MENU_BAR)] = actions
    owner = 0 if window is None else key(window.handle)
    _global_entries[(owner, int(MenuTarget.MENU_BAR))] = tuple(entries)
    follow(
        (owner, int(MenuTarget.MENU_BAR)),
        lambda: [entries],
        lambda owner: set_menu_bar(entries, owner),
        window,
    )


@dataclass(frozen=True, slots=True)
class TrayIcon:
    """What the tray shows: its title, and its icon (and a dark one) by
    name, file or bytes."""

    title: str | None = None
    name: str | None = None
    file: str | os.PathLike[str] | None = None
    data: bytes | None = None
    dark_file: str | os.PathLike[str] | None = None
    dark_data: bytes | None = None


def set_tray_menu(
    instance: CData,
    icon: TrayIcon,
    tooltip: str | None,
    entries: Sequence[MenuEntry],
) -> None:
    """The tray icon, with its menu."""
    count, array, actions, keep = _items(entries)

    def text(value: str | None) -> object:
        if value is None:
            return ffi.NULL
        c = ffi.new("char[]", utf8(value))
        keep.append(c)
        return c

    def path(value: str | os.PathLike[str] | None) -> object:
        if value is None:
            return ffi.NULL
        c = ffi.new("char[]", path_bytes(value))
        keep.append(c)
        return c

    def data(value: bytes | None) -> object:
        if value is None:
            return ffi.NULL
        c = ffi.from_buffer("uint8_t[]", value)
        keep.append(c)
        return c

    info = ffi.new(
        "MimiTrayInfo *",
        {
            "type": lib.MIMI_TYPE_TRAY_INFO,
            "title": text(icon.title),
            "iconName": text(icon.name),
            "iconFile": path(icon.file),
            "iconDataSize": len(icon.data or b""),
            "iconData": data(icon.data),
            "darkIconFile": path(icon.dark_file),
            "darkIconDataSize": len(icon.dark_data or b""),
            "darkIconData": data(icon.dark_data),
            "tooltip": text(tooltip),
            "itemCount": count,
            "items": array,
        },
    )
    check(lib.mimiSetTray(instance, info), "mimiSetTray")
    _app_menus[int(MenuTarget.TRAY)] = actions
    _global_entries[(0, int(MenuTarget.TRAY))] = tuple(entries)
    follow(
        (0, int(MenuTarget.TRAY)),
        lambda: [entries],
        lambda _: set_tray_menu(instance, icon, tooltip, entries),
    )


def chosen_without_node(event: CData) -> None:
    """A choice from the app's own menu bar or the tray."""
    menu, item_id = READERS[event.type](event)
    assert isinstance(menu, int)
    assert isinstance(item_id, int)
    action = _app_menus.get(menu, {}).get(item_id)
    if action is not None:
        ran()
        action()


def forget() -> None:
    """The app ended: its menu bar's and tray's actions go, and no menu is
    followed."""
    global _refresh_waits
    _refresh_waits = False
    _app_menus.clear()
    _global_entries.clear()
    _followed.clear()
