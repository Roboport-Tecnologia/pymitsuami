"""Table: mitsuami's examples/table.rs.

- Files under column headers: a lane, Name (with an icon, taking the room
  left), Size, Kind and Modified. Resize the columns by their headers'
  edges, as the platform lets you.
- Press a header to sort by it; again, the other way round. Kind has no
  sort key, so its header doesn't sort. The app sorts the data: the header
  shows how.
- Select one or several rows (a switch changes the selection mode),
  activate one (double-click or Return), add and remove rows, and scroll
  to the last.
- The lane is drawn by the app, as a Git client draws its commit graph: a
  line through every row and a dot in the kind's colour. Its cells fill
  their rows (`TableColumnFlags.FILLS_ROW`), without the room the platform
  puts around a cell, so the line joins from row to row.
- A raw platform setting, through `.native()`.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from dataclasses import dataclass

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

SECONDARY = mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)

KINDS = [
    ("txt", "Plain Text"),
    ("png", "PNG Image"),
    ("pdf", "PDF Document"),
    ("zip", "ZIP Archive"),
]


@dataclass(frozen=True)
class File:
    id: int
    name: str
    size: int  # In bytes.
    kind: str
    modified: int  # Days ago.


def file(id: int) -> File:
    extension, kind = KINDS[id % len(KINDS)]
    return File(
        id,
        f"File {id}.{extension}",
        (id * 7919 % 5000) * 1024 + 300,
        kind,
        id * 13 % 40,
    )


def human_size(size: int) -> str:
    if size < 1_000:
        return f"{size} bytes"
    if size < 1_000_000:
        return f"{size / 1e3:.0f} KB"
    return f"{size / 1e6:.1f} MB"


def icon_for(kind: str) -> str:
    image = kind.startswith("PNG")
    return per_toolkit(
        macos="photo" if image else "doc",
        gtk="image-x-generic" if image else "text-x-generic",
        kde="image-x-generic" if image else "text-x-generic",
        windows="" if image else "",
    )


def color_for(kind: str) -> mi.Color:
    """Each kind's dot in the lane."""
    return {
        "Plain Text": mi.Color.rgba(50, 120, 230),
        "PNG Image": mi.Color.rgba(50, 170, 80),
        "PDF Document": mi.Color.rgba(230, 60, 60),
    }.get(kind, mi.Color.rgba(240, 150, 30))


def lane(dot: mi.Color) -> mi.Node:
    """A lane through the rows, drawn to the cell's size: the row is as
    high as the platform makes it."""

    def draw(canvas: mi.Canvas, size: mi.Size) -> None:
        x = size.width / 2
        line = mi.VectorPath().move_to(x, 0).line_to(x, size.height)
        canvas.path(line, SECONDARY, stroke_width=2)
        d = 8
        canvas.ellipse((x - d / 2, size.height / 2 - d / 2, d, d), dot)

    side = round(mi.platform_metrics().body_size)
    view = mi.DrawnView(draw, size=(side, side), grow=1, align_self=mi.Align.STRETCH)
    view.a11y_role = mi.A11yRole.IMAGE
    return view


# WinUI's header pads its title more than the others and keeps room for the
# sort glyph.
LANE_WIDTH = per_toolkit(macos=44, gtk=44, kde=44, windows=72)
COLUMNS = [
    mi.TableColumn("Lane", LANE_WIDTH, mi.TableColumnFlags.FILLS_ROW),
    mi.TableColumn(
        "Name", 0, mi.TableColumnFlags.EXPAND | mi.TableColumnFlags.SORTABLE
    ),
    mi.TableColumn("Size", 80, mi.TableColumnFlags.SORTABLE),
    mi.TableColumn("Kind", 110),
    mi.TableColumn("Modified", 100, mi.TableColumnFlags.SORTABLE),
]
# The sortable columns, by index: their names and sort keys.
SORTS: dict[int, tuple[str, Callable[[File], int]]] = {
    1: ("Name", lambda f: f.id),
    2: ("Size", lambda f: f.size),
    4: ("Modified", lambda f: f.modified),
}


def cell(f: File, column: int) -> mi.Node:
    match column:
        case 0:
            return lane(color_for(f.kind))
        case 1:
            return mi.Row(
                mi.Icon(icon_for(f.kind), a11y_hidden=True),
                mi.Text(f.name, max_lines=1, grow=1, shrink=1, basis=0),
                gap=mi.Spacing.SM,
                align_items=mi.Align.CENTER,
            )
        case 2:
            return mi.Text(human_size(f.size), text_align=mi.TextAlign.END, max_lines=1)
        case 3:
            return mi.Text(f.kind, max_lines=1)
        case _:
            days = {0: "Today", 1: "Yesterday"}.get(
                f.modified, f"{f.modified} days ago"
            )
            return mi.Text(days, max_lines=1)


class Sorted:
    """Files as the header shows them sorted."""

    def __init__(self, files: list[File]) -> None:
        self.files = files
        self.column = 1
        self.order = mi.SortOrder.ASCENDING

    def shown(self) -> list[File]:
        files = sorted(self.files, key=SORTS[self.column][1])
        if self.order == mi.SortOrder.DESCENDING:
            files.reverse()
        return files

    def table(self, height: float) -> mi.TableView[File]:
        view = mi.TableView(
            self.shown(), columns=COLUMNS, build=cell, key=lambda f: f.id, height=height
        )
        view.set_sort(self.column, self.order)

        @view.sort_changed.connect
        def sort(column: int, order: mi.SortOrder) -> None:
            self.column, self.order = column, order
            view.items = self.shown()

        return view


def playground() -> mi.Node:
    files = Sorted([file(i) for i in range(200)])
    next_id = 200
    activated: int | None = None
    view = files.table(300)
    view.selection_mode = mi.SelectionMode.MULTIPLE
    view.list_style = mi.ListStyle.FRAMED
    view.grow = 1
    status = caption("")
    remove = mi.Button("Remove selected", enabled=False)

    def update() -> None:
        last = "none" if activated is None else file(activated).name
        order = "Ascending" if files.order == mi.SortOrder.ASCENDING else "Descending"
        selected = len(view.selected)
        remove.enabled = selected > 0
        status.text = (
            f"Sorted by {SORTS[files.column][0]}, {order}; "
            f"{selected} of {len(files.files)} selected; last activated: {last}"
        )

    def add() -> None:
        nonlocal next_id
        new = file(next_id)
        next_id += 1
        files.files.append(new)
        view.items = files.shown()
        view.selected = [new]
        update()

    @remove.clicked.connect
    def remove_selected() -> None:
        gone = {f.id for f in view.selected}
        files.files = [f for f in files.files if f.id not in gone]
        view.items = files.shown()
        view.selected = []
        update()

    def scroll_to_last() -> None:
        shown = files.shown()
        if shown:
            view.scroll_to_item(shown[-1])

    @view.activated.connect
    def activate(f: File) -> None:
        nonlocal activated
        activated = f.id
        update()

    def several(on: bool) -> None:
        view.selection_mode = (
            mi.SelectionMode.MULTIPLE if on else mi.SelectionMode.SINGLE
        )

    view.selection_changed.connect(lambda _: update())
    view.sort_changed.connect(lambda _column, _order: update())
    update()
    shown = section(
        "Files",
        mi.Row(
            mi.Button("Add", on_clicked=add),
            remove,
            mi.Button("Scroll to last", on_clicked=scroll_to_last),
            mi.Text("Select several"),
            mi.Switch("Select several", checked=True, on_toggled=several),
            gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        view,
        status,
    )
    shown.grow = 1
    return shown


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native table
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
            lambda view: gtk(
                "gtk_column_view_set_show_column_separators", ctypes.c_int
            )(view, True),
            "GTK: show-column-separators draws a line between columns.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(alternatingRows=True),
                "Qt Quick: alternatingRows stripes the rows.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: SingleSelectionFollowsFocus off lets the arrow keys move without "
            "selecting; Space selects."
        ),
    )
    return section(
        "A platform option",
        tweaked(Sorted([file(i) for i in range(8)]).table(180), tweak),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return mi.ScrollView(page_of(playground(), platform_option()))
