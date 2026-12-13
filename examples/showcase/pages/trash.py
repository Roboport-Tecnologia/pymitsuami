"""Trash: mitsuami's examples/trash.rs.

- The page makes a few files and a folder in a folder of its own
  (`mitsuami trash example`, in the user's cache folder on Linux, the
  temporary folder elsewhere) and lists them. Select some and press Move
  to Trash: they go to the platform's trash, as its file manager's would,
  and Finder's Put Back, Files' and Dolphin's Restore, or the Recycle
  Bin's Restore bring them back. Refresh lists what's there again; Make
  Files puts back any that are missing.
- Where the disk has no trash, the app asks whether to delete them right
  away, as Finder and Files do.
- On Windows the shell asks first when the Recycle Bin's settings say so,
  as Explorer's Delete does. Saying no moves nothing.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import mitsuami as mi


def folder() -> Path:
    """The folder the example's files go in. Linux's temporary folder is
    shared by every user, who could make this folder first and plant links
    in it, so there it's the user's cache folder, which is usually on the
    disk with the home trash (gio won't trash in `$XDG_RUNTIME_DIR`, a
    system mount); macOS's and Windows' are per user."""
    if sys.platform in ("darwin", "win32"):
        base = Path(tempfile.gettempdir())
    else:
        cache = os.environ.get("XDG_CACHE_HOME", "")
        base = Path(cache) if os.path.isabs(cache) else Path.home() / ".cache"
    return base / "mitsuami trash example"


def listing() -> list[Path]:
    """What's in the folder, by name."""
    try:
        return sorted(folder().iterdir())
    except OSError:
        return []


def make_files() -> None:
    """Puts back the files and the folder the example starts with."""
    where = folder()
    for name in ("Notes.txt", "Shopping list.txt", "Draft.md"):
        path = where / name
        if not path.exists():
            with contextlib.suppress(OSError):
                where.mkdir(parents=True, exist_ok=True)
                path.write_text(f"This is {name}.\n")
    with contextlib.suppress(OSError):
        (where / "Old photos").mkdir(parents=True, exist_ok=True)


def items(count: int) -> str:
    return "1 item" if count == 1 else f"{count} items"


def move_to_trash(paths: list[Path], said: Callable[[str], None]) -> None:
    """Moves `paths` to the trash, or deletes them for good if their disk
    has none and the user agrees. Says what happened."""
    count = len(paths)

    def delete(left: list[Path]) -> None:
        try:
            for path in left:
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
        except OSError as error:
            said(f"Couldn't delete them: {error}")
        else:
            said("Deleted them.")

    def unavailable() -> None:
        # Those before the one that failed are in the trash already.
        left = [p for p in paths if p.exists()]

        def answered(answer: int | None) -> None:
            if answer != 0:
                said("Nothing was deleted.")
            else:
                delete(left)

        mi.show_alert(
            f"Delete {items(len(left))} immediately?",
            "This disk has no trash. You can't undo this action.",
            [mi.AlertButton("Delete", destructive=True), "Cancel"],
            style=mi.AlertStyle.WARNING,
        ).then(answered)

    def done(request: mi.Request[None]) -> None:
        error = request.exception()
        if error is None:
            said(f"Moved {items(count)} to the trash.")
        elif isinstance(error, mi.RequestCancelledError):
            said("Nothing was moved.")
        elif (
            isinstance(error, mi.RequestError)
            and error.outcome == mi.RequestOutcome.UNAVAILABLE
        ):
            unavailable()
        else:
            said(f"Couldn't move them to the trash: {error}")

    mi.move_to_trash(paths).add_done_callback(done)


def row(path: Path) -> mi.Node:
    return mi.Row(
        mi.Text(path.name), padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD)
    )


def page() -> mi.Node:
    make_files()
    status = mi.Text("", test_id="status")
    files = mi.ListView(
        listing(),
        build=row,
        selection_mode=mi.SelectionMode.MULTIPLE,
        list_style=mi.ListStyle.FRAMED,
        grow=1,
        min_height=120,
    )
    trash_button = mi.Button("Move to Trash", enabled=False)

    def refresh() -> None:
        if files.is_destroyed:
            return
        kept = [p for p in files.selected if p.exists()]
        files.items = listing()
        files.selected = kept
        trash_button.enabled = bool(kept)

    def said(what: str) -> None:
        if not status.is_destroyed:
            status.text = what
        refresh()

    def make() -> None:
        make_files()
        refresh()

    trash_button.clicked.connect(lambda: move_to_trash(list(files.selected), said))
    files.selection_changed.connect(
        lambda selected: setattr(trash_button, "enabled", bool(selected))
    )
    return mi.Column(
        mi.Text(
            f"In {folder()}",
            text_color=mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL),
        ),
        files,
        mi.Row(
            trash_button,
            mi.Button("Refresh", on_clicked=refresh),
            mi.Button("Make Files", on_clicked=make),
            gap=mi.Spacing.SM,
        ),
        status,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.MD,
        grow=1,
    )
