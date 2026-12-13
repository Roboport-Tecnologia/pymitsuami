"""List: mitsuami's examples/list.rs.

- The two styles: edge to edge, as in a sidebar or a window's main
  content, and framed, as inside a form.
- A playground: add and remove rows, select one or several (a switch
  changes the selection mode), activate one (double-click or Return), and
  scroll to the last.
- A raw platform setting, through `.native()`. Lists have no semantic
  options past their rows, selection and style: what platforms offer is
  each one's own.
"""

from __future__ import annotations

import ctypes

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of

FRUIT = [
    "Apple",
    "Banana",
    "Cherry",
    "Date",
    "Elderberry",
    "Fig",
    "Grape",
    "Honeydew",
    "Kiwi",
    "Lemon",
    "Mango",
    "Nectarine",
]


def row(text: str) -> mi.Node:
    return mi.Row(
        mi.Text(text), padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD)
    )


def fruit_list(style: mi.ListStyle) -> mi.ListView[str]:
    return mi.ListView(FRUIT, build=row, list_style=style, height=140, grow=1)


def gallery() -> mi.Node:
    return section(
        "Styles",
        mi.Row(
            mi.Column(
                caption("Plain"),
                fruit_list(mi.ListStyle.PLAIN),
                gap=mi.Spacing.SM,
                grow=1,
            ),
            mi.Column(
                caption("Framed"),
                fruit_list(mi.ListStyle.FRAMED),
                gap=mi.Spacing.SM,
                grow=1,
            ),
            gap=mi.Spacing.LG,
        ),
    )


def playground() -> mi.Node:
    """A list of numbered rows to add to, select in, remove from and
    scroll."""
    next_row = 21
    activated: int | None = None
    rows = mi.ListView(
        range(1, 21),
        build=lambda n: row(f"Row {n}"),
        selection_mode=mi.SelectionMode.MULTIPLE,
        list_style=mi.ListStyle.FRAMED,
        height=160,
    )
    status = caption("")
    remove = mi.Button("Remove selected", enabled=False)

    def update() -> None:
        last = "none" if activated is None else f"Row {activated}"
        selected = len(rows.selected)
        remove.enabled = selected > 0
        status.text = (
            f"{selected} of {len(rows.items)} selected; last activated: {last}"
        )

    def add() -> None:
        nonlocal next_row
        rows.append(next_row)
        next_row += 1
        update()

    @remove.clicked.connect
    def remove_selected() -> None:
        rows.remove(*rows.selected)
        rows.selected = []
        update()

    def scroll_to_last() -> None:
        if rows.items:
            rows.scroll_to_item(rows.items[-1])

    @rows.activated.connect
    def activate(n: int) -> None:
        nonlocal activated
        activated = n
        update()

    def several(on: bool) -> None:
        rows.selection_mode = (
            mi.SelectionMode.MULTIPLE if on else mi.SelectionMode.SINGLE
        )

    rows.selection_changed.connect(lambda _: update())
    update()
    return section(
        "Try it",
        mi.Row(
            mi.Button("Add", on_clicked=add),
            remove,
            mi.Button("Scroll to last", on_clicked=scroll_to_last),
            gap=mi.Spacing.SM,
        ),
        mi.Row(
            mi.Text("Select several"),
            mi.Switch("Select several", checked=True, on_toggled=several),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        rows,
        status,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native list
    view."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                lambda view: objc(view).setUsesAlternatingRowBackgroundColors_(True),
                "AppKit: usesAlternatingRowBackgroundColors stripes the rows.",
            ),
        ),
        gtk=Tweak(
            lambda view: gtk("gtk_list_view_set_show_separators", ctypes.c_int)(
                view, True
            ),
            "GTK: show-separators draws a line between rows.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(keyNavigationWraps=True),
                "Qt Quick: keyNavigationWraps moves from the last row to the first "
                "with the arrow keys, and back.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: SingleSelectionFollowsFocus off lets the arrow keys move "
            "without selecting; Space selects."
        ),
    )
    return section(
        "A platform option",
        tweaked(
            mi.ListView(FRUIT, build=row, list_style=mi.ListStyle.FRAMED, height=140),
            tweak,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return mi.ScrollView(page_of(gallery(), playground(), platform_option()))
