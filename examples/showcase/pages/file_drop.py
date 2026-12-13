"""File drop: mitsuami's examples/file_drop.rs.

Drag files and folders from Finder, Files, Dolphin or Explorer onto the
page's groups.

- "Disc images" takes .iso and .cue files and folders: while they're over
  it the platform shows it'll copy them, and its heading says so; other
  files are refused, and it doesn't light up for them.
- "Anything" takes any file, but no folders.
- What was dropped is listed under them, newest first. Dragging isn't
  reachable from the keyboard or a screen reader, so "Add…" opens the
  platform's file dialog as the other way in: disc images first, and every
  file as a second filter, so one the types miss can still be chosen. It
  opens in the folder the last files came from.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import mitsuami as mi

SECONDARY = mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)


def zone(
    title: str,
    hint: str,
    flags: mi.FileDropFlags,
    extensions: Sequence[str],
    dropped: Callable[[list[str]], None],
) -> mi.Node:
    group = mi.Group(mi.Text(hint, text_color=SECONDARY), title=title, grow=1)
    group.accept_files(flags, extensions)
    group.files_dropped.connect(
        lambda paths: dropped([f"{title}: {path}" for path in paths])
    )
    group.file_drop_hover_changed.connect(
        lambda over: setattr(
            group, "title", f"{title}: release to add" if over else title
        )
    )
    return group


def window() -> mi.Node:
    lines = mi.Column(gap=mi.Spacing.XS)
    nothing = mi.Text("Nothing yet", text_color=SECONDARY)
    lines.add(nothing)
    # Where the last files chosen were: the dialog opens there next.
    last_folder: Path | None = None

    def dropped(added: list[str]) -> None:
        nothing.hidden = True
        # Newest first, in the order they came.
        for line in reversed(added):
            lines.insert(1, mi.Text(line, max_lines=1))

    def add() -> None:
        def chosen(files: tuple[Path, ...] | None) -> None:
            nonlocal last_folder
            if files is None or not files or lines.is_destroyed:
                return
            last_folder = files[0].parent
            dropped([f"Added: {path}" for path in files])

        mi.open_files(
            "Add disc images",
            multiple=True,
            filters=[
                mi.FileFilter("Disc images", ["iso", "cue"]),
                # No extensions: every file.
                mi.FileFilter("All files", []),
            ],
            start_folder=last_folder,
        ).then(chosen)

    return mi.Column(
        mi.Row(
            zone(
                "Disc images",
                "Drop .iso, .cue files or folders here",
                mi.FileDropFlags.FOLDERS,
                ["iso", "cue"],
                dropped,
            ),
            zone(
                "Anything",
                "Drop any file here",
                mi.FileDropFlags.ANY_FILE,
                [],
                dropped,
            ),
            gap=mi.Spacing.LG,
        ),
        mi.Row(
            mi.Text("Dropped", text_style=mi.TextStyle.HEADLINE, grow=1),
            mi.Button("Add…", on_clicked=add),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.ScrollView(lines, grow=1),
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
    )
