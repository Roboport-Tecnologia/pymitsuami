"""Menus and shortcuts: context menus, button menus and menu bars, each
item with an action, and the keys a node takes.

A menu goes to the library flat (MimiMenuItem: a submenu is its begin, its
items and its end), each item with an id; choosing one sends
MENU_ITEM_CHOSEN with that id, and its action runs. A menu built as it
opens answers MENU_OPENING with mimiSetMenu before the callback returns.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, cast

from mitsuami.raw import ffi, lib

from ._core import HAND_WRITTEN_EVENTS, READERS, NodeCore, utf8, verify_access
from ._enums import (
    Key,
    MenuCheck,
    MenuItemKind,
    MenuRole,
    MenuTarget,
    ShortcutModifierFlags,
)
from ._errors import check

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


@dataclass(frozen=True, slots=True)
class MenuItem:
    """An item: choosing it calls `action`."""

    title: str
    action: Callable[[], object] | None = None
    shortcut: Shortcut | None = None
    check: MenuCheck = MenuCheck.NONE
    role: MenuRole = MenuRole.NONE
    """An item every app has (About, Settings, Quit), which a platform may
    move to a place of its own (macOS' app menu). Menu bars only."""
    disabled: bool = False


@dataclass(frozen=True, slots=True)
class MenuSeparator:
    """A line between groups of items."""


@dataclass(frozen=True, slots=True)
class Submenu:
    title: str
    items: Sequence[MenuEntry] = field(default_factory=tuple)


type MenuEntry = MenuItem | MenuSeparator | Submenu

SEPARATOR: Final = MenuSeparator()


def flatten(
    entries: Sequence[MenuEntry], first_id: int = 1
) -> tuple[list[dict[str, object]], dict[int, Callable[[], object]], list[object]]:
    """The C items, the actions by id (counted from `first_id`), and the
    strings to keep referenced."""
    items: list[dict[str, object]] = []
    actions: dict[int, Callable[[], object]] = {}
    keep: list[object] = []

    def text(value: str) -> object:
        c = ffi.new("char[]", utf8(value))
        keep.append(c)
        return c

    def walk(level: Sequence[MenuEntry]) -> None:
        for entry in level:
            base: dict[str, object] = {"type": lib.MIMI_TYPE_MENU_ITEM}
            if isinstance(entry, MenuSeparator):
                items.append({**base, "kind": int(MenuItemKind.SEPARATOR)})
            elif isinstance(entry, Submenu):
                items.append(
                    {
                        **base,
                        "kind": int(MenuItemKind.SUBMENU_BEGIN),
                        "title": text(entry.title),
                    }
                )
                walk(entry.items)
                items.append({**base, "kind": int(MenuItemKind.SUBMENU_END)})
            else:
                item_id = first_id + len(actions)
                if entry.action is not None:
                    actions[item_id] = entry.action
                items.append(
                    {
                        **base,
                        "kind": int(MenuItemKind.ITEM),
                        "title": text(entry.title),
                        "id": item_id,
                        "check": int(entry.check),
                        "role": int(entry.role),
                        "shortcut": entry.shortcut._c() if entry.shortcut else {},
                        "disabled": entry.disabled,
                    }
                )
                # Ids count every item, with an action or not.
                actions.setdefault(item_id, _nothing)

    walk(entries)
    return items, actions, keep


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


def set_menu(node: NodeCore, entries: Sequence[MenuEntry], target: MenuTarget) -> None:
    count, array, actions, _keep = _items(entries)
    check(lib.mimiSetMenu(node.handle, int(target), count, array), "mimiSetMenu")
    _actions(node)[int(target)] = actions


# The property that has a node's menu built as it opens, by its menu. A
# table, not names: the registry lists both under MENU_OPENING's enabledby,
# without saying which menu each builds.
_BUILDS: Final = {
    MenuTarget.CONTEXT_MENU: "MIMI_BOOL_PROPERTY_BUILDS_CONTEXT_MENU",
    MenuTarget.BUTTON_MENU: "MIMI_BOOL_PROPERTY_BUILDS_BUTTON_MENU",
}


def build_menu(
    node: NodeCore,
    builder: Callable[[], Sequence[MenuEntry]] | None,
    target: MenuTarget,
) -> None:
    prop = getattr(lib, _BUILDS[target])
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
        action()


def _opening(node: NodeCore, event: CData) -> None:
    (menu,) = READERS[event.type](event)
    assert isinstance(menu, int)
    builders = node._values.get("_menu_builders", {})
    assert isinstance(builders, dict)
    builder = builders.get(menu)
    if builder is not None:
        # The answer: the menu set now is the one shown.
        set_menu(node, builder(), MenuTarget(menu))


HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_MENU_ITEM_CHOSEN] = _chosen
HAND_WRITTEN_EVENTS[lib.MIMI_TYPE_EVENT_DATA_MENU_OPENING] = _opening


# ── Menu bars ───────────────────────────────────────────────────────────────

# The app's own menu bar's and the tray's actions, by menu: their choices
# come with no node.
_app_menus: dict[int, dict[int, Callable[[], object]]] = {}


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


def set_tray_menu(
    instance: CData,
    title: str | None,
    icon_name: str | None,
    icon_file: str | None,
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

    info = ffi.new(
        "MimiTrayInfo *",
        {
            "type": lib.MIMI_TYPE_TRAY_INFO,
            "title": text(title),
            "iconName": text(icon_name),
            "iconFile": text(icon_file),
            "tooltip": text(tooltip),
            "itemCount": count,
            "items": array,
        },
    )
    check(lib.mimiSetTray(instance, info), "mimiSetTray")
    _app_menus[int(MenuTarget.TRAY)] = actions


def chosen_without_node(event: CData) -> None:
    """A choice from the app's own menu bar or the tray."""
    menu, item_id = READERS[event.type](event)
    assert isinstance(menu, int)
    assert isinstance(item_id, int)
    action = _app_menus.get(menu, {}).get(item_id)
    if action is not None:
        action()


def forget() -> None:
    """The app ended: its menu bar's and tray's actions go."""
    _app_menus.clear()
