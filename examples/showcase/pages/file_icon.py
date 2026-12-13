"""File icon: mitsuami's examples/file_icon.rs.

- A folder's items (the home folder's to start with; Choose Folder… picks
  another), each with the icon the platform's file manager gives it: an
  app's own, a folder's (a custom one too), a document's by its type. On
  Linux they're the icon theme's, by the file's content type.
- Size makes them larger, as a file manager's zoom does.
- Thumbnails shows previews of what's in the files (pictures, PDFs,
  documents) where the platform makes them: QuickLook's on macOS, the
  shell's on Windows, and on GNOME those the desktop has made already
  (open the folder in Files first). KDE's are KIO's, which a Qt Quick app
  doesn't have, so there it shows icons.
- By Name shows each item's icon from its name alone (a plain folder's for
  folders), as for files that aren't on disk: nothing is read, so apps and
  custom folder icons turn generic.
"""

from __future__ import annotations

from pathlib import Path

import mitsuami as mi

SIZES = [("Small", 16.0), ("Medium", 32.0), ("Large", 64.0), ("Huge", 128.0)]


def listing(folder: Path) -> list[Path]:
    """The folder's items, by name, dot files left out."""
    try:
        paths = [p for p in folder.iterdir() if not p.name.startswith(".")]
    except OSError:
        return []
    return sorted(paths, key=lambda p: p.name.lower())


def page() -> mi.Node:
    folder = Path.home()
    size = 1
    thumbnails = False
    by_name = False
    # The icons shown now: those the list built and hasn't let go.
    icons: list[tuple[mi.FileIcon, bool]] = []

    def lookup(is_folder: bool) -> mi.FileLookup:
        if not by_name:
            return mi.FileLookup.DISK
        return mi.FileLookup.FOLDER if is_folder else mi.FileLookup.FILE_NAME

    def update_icons() -> None:
        icons[:] = [(icon, d) for icon, d in icons if not icon.is_destroyed]
        for icon, is_folder in icons:
            icon.size = SIZES[size][1]
            icon.thumbnail = thumbnails
            icon.file_lookup = lookup(is_folder)

    def row(path: Path) -> mi.Node:
        is_folder = path.is_dir()
        icon = mi.FileIcon(
            path,
            size=SIZES[size][1],
            thumbnail=thumbnails,
            file_lookup=lookup(is_folder),
        )
        icons.append((icon, is_folder))
        return mi.Row(
            icon,
            mi.Text(path.name, max_lines=1),
            padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD),
            gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        )

    shown = mi.Text(str(folder), grow=1, max_lines=1, min_width=0)
    files = mi.ListView(
        listing(folder),
        build=row,
        list_style=mi.ListStyle.FRAMED,
        grow=1,
        min_height=160,
    )

    def choose() -> None:
        def chosen(paths: tuple[Path, ...] | None) -> None:
            nonlocal folder
            if paths is not None and paths and not files.is_destroyed:
                folder = paths[0]
                shown.text = str(folder)
                files.items = listing(folder)

        mi.open_files(folders=True, start_folder=folder).then(chosen)

    def set_size(index: int) -> None:
        nonlocal size
        size = index
        update_icons()

    def set_thumbnails(on: bool) -> None:
        nonlocal thumbnails
        thumbnails = on
        update_icons()

    def set_by_name(on: bool) -> None:
        nonlocal by_name
        by_name = on
        update_icons()

    return mi.Column(
        mi.Row(
            shown,
            mi.Button("Choose Folder…", on_clicked=choose),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(
            mi.Select(
                label="Size",
                options=[name for name, _ in SIZES],
                selected=size,
                on_selection_changed=set_size,
            ),
            mi.Switch("Thumbnails", on_toggled=set_thumbnails),
            mi.Switch("By Name", on_toggled=set_by_name),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        files,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.MD,
        grow=1,
    )
