"""Keys: mitsuami's examples/keys.rs.

A folder's files in a list. Focus the list (click a row, or Tab) and press
the keys the platform's file manager uses:

- Move to Trash, on the list: ⌘⌫ on macOS, Delete elsewhere.
- Quick Look on Space, on macOS only: GTK's and XAML's lists keep Space, as
  it selects the focused row there.
- Rename with F2 and Refresh with F5, off macOS, on the column around the
  list: the list doesn't use them, so they go up to it.

The focused control's own keys stay its own: the arrows move the
selection, and in the Filter field Space and Delete edit the text. Nothing
shows keys taken this way, so each command has a button too.
"""

from __future__ import annotations

from dataclasses import dataclass

import mitsuami as mi
from showcase.common import per_toolkit


def start() -> list[str]:
    return ["Notes.txt", "Photo.png", "Report.pdf", "Todo.md", "Budget.numbers"]


def row(name: str) -> mi.Node:
    return mi.Row(
        mi.Text(name), padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD)
    )


@dataclass(frozen=True)
class Keys:
    """The keys the platform's file manager has for these commands:
    Finder's, and those Nautilus, Dolphin and File Explorer agree on."""

    trash: mi.Shortcut
    preview: mi.Shortcut | None
    rename: mi.Shortcut | None
    refresh: mi.Shortcut | None


def keys() -> Keys:
    finder = Keys(
        trash=mi.Shortcut(mi.Key.BACKSPACE, mi.ShortcutModifierFlags.PRIMARY),
        preview=mi.Shortcut(" "),
        # Finder renames with Return and has no Refresh.
        rename=None,
        refresh=None,
    )
    others = Keys(
        trash=mi.Shortcut(mi.Key.DELETE),
        preview=None,
        rename=mi.Shortcut.function(2),
        refresh=mi.Shortcut.function(5),
    )
    return per_toolkit(macos=finder, gtk=others, kde=others, windows=others)


def page() -> mi.Node:
    files = start()
    log = mi.Text("Focus the list and press a key.", test_id="log")

    def say(what: str) -> None:
        log.text = what

    def names() -> str:
        return ", ".join(file_list.selected)

    def show() -> None:
        wanted = search.text.lower()
        file_list.items = [f for f in files if wanted in f.lower()]
        selection_changed(file_list.selected)

    def trash() -> None:
        gone = file_list.selected
        if not gone:
            return
        files[:] = [f for f in files if f not in gone]
        file_list.selected = []
        show()
        say(f"Moved {', '.join(gone)} to the Trash.")

    def preview() -> None:
        say(f"Quick Look: {names()}.")

    def rename() -> None:
        say(f"Rename {names()}.")

    def refresh() -> None:
        files[:] = start()
        show()
        say("Refreshed.")

    search = mi.SearchInput(a11y_label="Filter", placeholder="Filter")
    search.text_changed.connect(lambda _: show())
    file_list = mi.ListView(
        build=row,
        selection_mode=mi.SelectionMode.MULTIPLE,
        a11y_label="Files",
        height=180,
    )
    commands = keys()
    actions = {commands.trash: trash}
    if commands.preview is not None:
        actions[commands.preview] = preview
    file_list.keys = list(actions)
    file_list.key_pressed.connect(lambda key: actions[key]())

    buttons = [
        mi.Button("Move to Trash", enabled=False, on_clicked=trash),
        mi.Button("Quick Look", enabled=False, on_clicked=preview),
        mi.Button("Rename", enabled=False, on_clicked=rename),
    ]

    @file_list.selection_changed.connect
    def selection_changed(selected: tuple[str, ...]) -> None:
        for button in buttons:
            button.enabled = bool(selected)

    column = mi.Column(
        search,
        file_list,
        mi.Row(*buttons, mi.Button("Refresh", on_clicked=refresh), gap=mi.Spacing.SM),
        log,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.MD,
    )
    column_actions = {
        key: action
        for key, action in ((commands.rename, rename), (commands.refresh, refresh))
        if key is not None
    }
    if column_actions:
        column.keys = list(column_actions)
        column.key_pressed.connect(lambda key: column_actions[key]())
    show()
    return column
