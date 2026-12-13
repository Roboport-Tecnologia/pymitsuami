"""Shortcuts: mitsuami's examples/shortcuts.rs.

Shortcuts with keys that type no character. A folder browser's Go and File
menus, with the keys the platform's file manager uses. Each platform shows
them its own way (⌘↑ on macOS, Alt+Up elsewhere), from the same `Shortcut`.

- Go > Back, Forward and Enclosing Folder: ⌘[, ⌘] and ⌘↑ in Finder;
  Alt+Left, Alt+Right and Alt+Up in Nautilus, Dolphin and File Explorer.
- Go > Home: ⇧⌘H in Finder, Alt+Home elsewhere.
- File > Move to Trash: ⌘⌫ in Finder, Delete elsewhere.
- File > Rename: F2 off macOS; Finder has no shortcut for it.
- File > Open has none of its own: the list opens a row on a double-click
  or Return, as the platform's list does.

The menus are the window's while the page is shown: it clears them as it
goes.
"""

from __future__ import annotations

from dataclasses import dataclass

import mitsuami as mi
from showcase.common import per_toolkit

PRIMARY = mi.ShortcutModifierFlags.PRIMARY
SHIFT = mi.ShortcutModifierFlags.SHIFT
ALT = mi.ShortcutModifierFlags.ALT
ARROW = " \u203a "  # Between a path's folders, as Finder's path bar.


def folders(path: list[str]) -> list[str]:
    """The folders under each folder, by path."""
    return {
        0: ["Documents", "Music", "Pictures"],
        1: ["2025", "2026"],
        2: ["Spring", "Autumn"],
    }.get(len(path), [])


def row(name: str) -> mi.Node:
    return mi.Row(
        mi.Text(name), padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD)
    )


@dataclass(frozen=True)
class Keys:
    back: mi.Shortcut
    forward: mi.Shortcut
    up: mi.Shortcut
    home: mi.Shortcut
    trash: mi.Shortcut
    rename: mi.Shortcut | None


def keys() -> Keys:
    finder = Keys(
        back=mi.Shortcut("[", PRIMARY),
        forward=mi.Shortcut("]", PRIMARY),
        up=mi.Shortcut(mi.Key.UP, PRIMARY),
        home=mi.Shortcut("h", PRIMARY | SHIFT),
        trash=mi.Shortcut(mi.Key.BACKSPACE, PRIMARY),
        rename=None,
    )
    others = Keys(
        back=mi.Shortcut(mi.Key.LEFT, ALT),
        forward=mi.Shortcut(mi.Key.RIGHT, ALT),
        up=mi.Shortcut(mi.Key.UP, ALT),
        home=mi.Shortcut(mi.Key.HOME, ALT),
        trash=mi.Shortcut(mi.Key.DELETE),
        rename=mi.Shortcut.function(2),
    )
    return per_toolkit(macos=finder, gtk=others, kde=others, windows=others)


def window_of(node: mi.Node) -> mi.Window | None:
    """The window a node is in, if it's in one."""
    window = node.window
    return window if isinstance(window, mi.Window) else None


def page() -> mi.Node:
    path: list[str] = []
    back: list[list[str]] = []
    forward: list[list[str]] = []
    trashed: list[list[str]] = []
    window: mi.Window | None = None
    log = mi.Text("Nothing chosen yet.", test_id="log")
    title = mi.Text("Home", text_style=mi.TextStyle.HEADLINE)

    def show() -> None:
        title.text = ARROW.join(["Home", *path])
        folder_list.items = [
            name for name in folders(path) if [*path, name] not in trashed
        ]

    def go(to: list[str]) -> None:
        nonlocal path
        back.append(path)
        forward.clear()
        path = to
        folder_list.selected = []
        show()

    def go_back() -> None:
        nonlocal path
        if not back:
            return
        forward.append(path)
        path = back.pop()
        show()

    def go_forward() -> None:
        nonlocal path
        if not forward:
            return
        back.append(path)
        path = forward.pop()
        show()

    def up() -> None:
        if path:
            go(path[:-1])

    def home() -> None:
        if path:
            go([])

    def open_selected() -> None:
        selected = folder_list.selected
        if selected:
            go([*path, selected[0]])

    def trash() -> None:
        for name in folder_list.selected:
            trashed.append([*path, name])
        folder_list.selected = []
        log.text = "Moved to the Trash."
        show()

    def rename() -> None:
        log.text = f"Rename {', '.join(folder_list.selected)}."

    shortcuts = keys()

    # Its items' enabled states follow the selection and the path, as
    # Rust's signals have them: functions, read as the menus are sent.
    def menus() -> None:
        if window is None or window.is_destroyed:
            return

        def selected() -> bool:
            return bool(folder_list.selected)

        window.set_menu_bar(
            [
                mi.Submenu(
                    "File",
                    [
                        mi.MenuItem("Open", open_selected, enabled=selected),
                        mi.MenuItem(
                            "Move to Trash", trash, shortcuts.trash, enabled=selected
                        ),
                        mi.MenuItem(
                            "Rename…", rename, shortcuts.rename, enabled=selected
                        ),
                    ],
                ),
                mi.Submenu(
                    "Go",
                    [
                        mi.MenuItem(
                            "Back", go_back, shortcuts.back, enabled=lambda: bool(back)
                        ),
                        mi.MenuItem(
                            "Forward",
                            go_forward,
                            shortcuts.forward,
                            enabled=lambda: bool(forward),
                        ),
                        mi.MenuItem(
                            "Enclosing Folder",
                            up,
                            shortcuts.up,
                            enabled=lambda: bool(path),
                        ),
                        mi.SEPARATOR,
                        mi.MenuItem(
                            "Home", home, shortcuts.home, enabled=lambda: bool(path)
                        ),
                    ],
                ),
            ]
        )

    folder_list = mi.ListView(build=row, a11y_label="Folders", height=160)
    folder_list.activated.connect(lambda name: go([*path, name]))

    root = mi.Column(title, folder_list, log, padding=mi.Spacing.XL, gap=mi.Spacing.MD)

    # GAP: a node can't hear when it's put in a window, as Rust's views
    # know theirs as they're built: the showcase adds the page once it's
    # built, so the window is read once that's done (posted).
    def attach() -> None:
        nonlocal window
        if not root.is_destroyed:
            window = window_of(root)
            menus()

    @root.destroyed.connect
    def clear() -> None:
        # The window may be gone already, as the app ends.
        if window is not None and not window.is_destroyed:
            window.set_menu_bar([])

    show()
    mi.post(attach)
    return root
