"""Dragging files out: mitsuami's examples/file_drag.rs.

- The page makes a few files and a folder in a folder of its own
  (`mitsuami drag example`, in the user's cache folder on Linux, the
  temporary folder elsewhere) and lists them, in a list and in a table.
  Drag a row to the file manager, the desktop, Mail or another app: it gets
  a copy of the file. Select several and drag one of them to drag them
  all, as a file manager drags a selection.
- "Notes (no file)" has no file, so it doesn't drag.
- Dragging isn't reachable from the keyboard or a screen reader, so Copy
  Paths puts the selection's paths on the clipboard, as another way out.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import mitsuami as mi


def folder() -> Path:
    """The folder the example's files go in. Linux's temporary folder is
    shared by every user, who could make this folder first and plant links
    in it, so there it's the user's cache folder; macOS's and Windows' are
    per user."""
    if sys.platform in ("darwin", "win32"):
        base = Path(tempfile.gettempdir())
    else:
        cache = os.environ.get("XDG_CACHE_HOME", "")
        base = Path(cache) if os.path.isabs(cache) else Path.home() / ".cache"
    return base / "mitsuami drag example"


@dataclass(frozen=True)
class Item:
    name: str
    kind: str
    file: Path | None
    """What dragging its row carries."""


def items() -> list[Item]:
    """The items, their files made if missing."""
    where = folder()
    with contextlib.suppress(OSError):
        (where / "Holiday photos").mkdir(parents=True, exist_ok=True)
    files = [
        ("Report.txt", "Plain text"),
        ("Budget.csv", "CSV document"),
        ("Draft.md", "Markdown"),
    ]
    result: list[Item] = []
    for name, kind in files:
        path = where / name
        if not path.exists():
            with contextlib.suppress(OSError):
                path.write_text(f"This is {name}, dragged out of mitsuami.\n")
        result.append(Item(name, kind, path))
    result.append(Item("Holiday photos", "Folder", where / "Holiday photos"))
    result.append(Item("Notes (no file)", "Nothing to drag", None))
    return result


def row(item: Item) -> mi.Node:
    return mi.Row(
        mi.Text(item.name), padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD)
    )


def cell(item: Item, column: int) -> mi.Node:
    return mi.Text(item.name if column == 0 else item.kind)


def page() -> mi.Node:
    all_items = items()
    status = mi.Text("", test_id="status")
    files = [(i, i.file) for i in all_items if i.file is not None]
    item_list = mi.ListView(
        all_items,
        build=row,
        key=lambda i: i.name,
        selection_mode=mi.SelectionMode.MULTIPLE,
        list_style=mi.ListStyle.FRAMED,
        height=150,
    )
    item_list.set_row_files(files)
    table = mi.TableView(
        all_items,
        columns=[
            mi.TableColumn("Name", flags=mi.TableColumnFlags.EXPAND),
            mi.TableColumn("Kind", width=140),
        ],
        build=cell,
        key=lambda i: i.name,
        selection_mode=mi.SelectionMode.MULTIPLE,
        list_style=mi.ListStyle.FRAMED,
        height=170,
    )
    table.set_row_files(files)
    copy = mi.Button("Copy Paths", enabled=False)

    @copy.clicked.connect
    def copy_paths() -> None:
        paths = [str(i.file) for i in item_list.selected if i.file is not None]
        count = len(paths)

        def done(request: mi.Request[None]) -> None:
            error = request.exception()
            status.text = (
                f"Copied {count} path(s)."
                if error is None
                else f"Couldn't copy: {error}"
            )

        mi.set_clipboard_text("\n".join(paths)).add_done_callback(done)

    item_list.selection_changed.connect(
        lambda selected: setattr(copy, "enabled", bool(selected))
    )
    return mi.Column(
        mi.Text(
            f"In {folder()}",
            text_color=mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL),
        ),
        mi.Text("List", text_style=mi.TextStyle.HEADLINE),
        item_list,
        mi.Row(copy, status, gap=mi.Spacing.SM, align_items=mi.Align.CENTER),
        mi.Text("Table", text_style=mi.TextStyle.HEADLINE),
        table,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.MD,
        grow=1,
    )
