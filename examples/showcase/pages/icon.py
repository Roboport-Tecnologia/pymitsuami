"""Icons: mitsuami's examples/icon.rs.

A disc library, as an emulator's disc picker lists its images: each
row has an icon from the platform's own set, and a button that shows
only its icon.

- The icons are each platform's own: SF Symbols on macOS, the icon
  theme's on Linux, Segoe Fluent Icons on Windows.
- The drive is in a group, the platform's box around related content,
  under its heading.
- The floppy drive's icon is the app's own, from SVG path data: no
  platform's set has a floppy, so the app draws one, and each platform
  draws it as it draws its symbolic icons, in their colours and sizes.
  Its Insert button shows the same icon.
- Move the slider: the drives' icons grow, as the platform sizes icons.
- The drive's icon is the accent colour and the rows' the secondary
  one: the platform's own, so they follow dark mode, high contrast and
  the user's accent. Switch to dark mode to see them follow.
- Turn off "Icons only": the row buttons show their caption beside the
  icon. VoiceOver, Orca, Narrator and friends read the caption either way.
- Drag .iso and .cue files or folders from the file manager onto the
  box at the bottom: they join the library. Other files are refused.
- The trash buttons remove their row. "Add" is the platform's menu
  button: its menu adds a disc of the kind chosen, and Guest tools is a
  submenu.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path

import mitsuami as mi
from showcase.common import per_toolkit


class Kind(enum.Enum):
    ISO = enum.auto()
    CUE = enum.auto()
    FOLDER = enum.auto()
    TOOLS = enum.auto()


def icon(kind: Kind) -> str:
    """Each kind's icon, in each platform's set."""
    match kind:
        case Kind.ISO:
            return per_toolkit(
                macos="opticaldisc",
                gtk="media-optical-symbolic",
                kde="media-optical",
                windows="",
            )
        case Kind.CUE:
            return per_toolkit(
                macos="list.bullet.rectangle",
                gtk="view-list-symbolic",
                kde="view-list-details",
                windows="",
            )
        case Kind.FOLDER:
            return per_toolkit(
                macos="folder", gtk="folder-symbolic", kde="folder", windows=""
            )
        case Kind.TOOLS:
            return per_toolkit(
                macos="wrench.and.screwdriver",
                gtk="applications-engineering-symbolic",
                kde="tools",
                windows="",
            )


def trash() -> str:
    return per_toolkit(
        macos="trash", gtk="user-trash-symbolic", kde="edit-delete", windows=""
    )


def eject() -> str:
    """Segoe Fluent Icons has no eject glyph: the button shows its caption."""
    return per_toolkit(
        macos="eject", gtk="media-eject-symbolic", kde="media-eject", windows=""
    )


def download() -> str:
    return per_toolkit(
        macos="square.and.arrow.down",
        gtk="folder-download-symbolic",
        kde="download",
        windows="",
    )


def add() -> str:
    return per_toolkit(
        macos="plus", gtk="list-add-symbolic", kde="list-add", windows=""
    )


# A floppy disk on a 24 grid, its shutter and label cut out (drawn the
# other way round, so they're holes).
FLOPPY = "M2 2H18L22 6V22H2Z M6 4V9H16V4Z M6 13V20H18V13Z"
FLOPPY_BOX = mi.Rect(0, 0, 24, 24)


@dataclass(frozen=True)
class Disc:
    id: int
    title: str
    path: str
    kind: Kind


LIBRARY = [
    (
        "Total Annihilation (1997)",
        "~/Downloads/Total_Annihilation_1997.iso",
        Kind.ISO,
    ),
    ("Mortal Kombat 1 & 2", "~/Downloads/MK2/cd/mk1&2.cue", Kind.CUE),
    ("Photos", "~/Downloads/Photos", Kind.FOLDER),
    ("Guest tools (3dfx)", "guest-tools-3dfx.iso", Kind.TOOLS),
]

SECONDARY = mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)
ACCENT = mi.Color.of_semantic(mi.SemanticColor.ACCENT)


def library() -> mi.Node:
    next_id = len(LIBRARY)
    icons_only = True
    rows = mi.Column(gap=mi.Spacing.MD)
    # Each row's button, which follows "Icons only".
    buttons: dict[int, mi.Button] = {}

    def row(disc: Disc) -> mi.Row:
        button = mi.Button(
            f"Remove {disc.title}",
            icon=trash(),
            icon_only=icons_only,
            style=mi.ButtonStyle.BORDERLESS,
        )
        buttons[disc.id] = button
        node = mi.Row(
            # Without a label, it's decorative.
            mi.Icon(icon(disc.kind), text_color=SECONDARY),
            mi.Column(
                mi.Text(disc.title),
                mi.Text(
                    disc.path,
                    text_style=mi.TextStyle.CAPTION,
                    text_color=SECONDARY,
                    max_lines=1,
                ),
                grow=1,
            ),
            button,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        )

        @button.clicked.connect
        def remove() -> None:
            del buttons[disc.id]
            node.destroy()

        return node

    def append(title: str, path: str, kind: Kind) -> None:
        nonlocal next_id
        rows.add(row(Disc(next_id, title, path, kind)))
        next_id += 1

    for i, (title, path, kind) in enumerate(LIBRARY):
        rows.add(row(Disc(i, title, path, kind)))

    def add_disc(kind: Kind) -> None:
        """Adds another of the library's discs of this kind."""
        title, path, _ = next(d for d in LIBRARY if d[2] == kind)
        append(title, path, kind)

    def add_dropped(paths: tuple[Path, ...]) -> None:
        """Discs dropped from the file manager, named after their files."""
        for path in paths:
            if path.suffix.lower() == ".cue":
                kind = Kind.CUE
            elif path.is_dir():
                kind = Kind.FOLDER
            else:
                kind = Kind.ISO
            append(path.stem, str(path), kind)

    disc_icon = mi.Icon(icon(Kind.ISO), label="Disc", text_color=ACCENT, size=32)
    floppy_icon = mi.Icon(label="Floppy", text_color=ACCENT, size=32)
    floppy_icon.set_vector_icon(FLOPPY, FLOPPY_BOX)
    insert = mi.Button("Insert")
    insert.set_vector_icon(FLOPPY, FLOPPY_BOX)

    size = mi.Slider(label="Drive icon size", grow=1)
    size.set_range(16, 64, 4)
    size.value = 32

    @size.number_changed.connect
    def resize(value: float) -> None:
        disc_icon.size = value
        floppy_icon.size = value

    only = mi.Checkbox("Icons only", checked=True)

    @only.toggled.connect
    def set_icons_only(on: bool) -> None:
        nonlocal icons_only
        icons_only = on
        for button in buttons.values():
            button.icon_only = on

    add_button = mi.MenuButton("Add", icon=add())
    add_button.set_menu(
        [
            mi.MenuItem("Disc image…", lambda: add_disc(Kind.ISO)),
            mi.MenuItem("CUE sheet…", lambda: add_disc(Kind.CUE)),
            mi.MenuItem("Folder…", lambda: add_disc(Kind.FOLDER)),
            mi.SEPARATOR,
            mi.Submenu(
                "Guest tools", [mi.MenuItem("3dfx", lambda: add_disc(Kind.TOOLS))]
            ),
        ],
        mi.MenuTarget.BUTTON_MENU,
    )

    drop_text = mi.Text("Drop .iso, .cue files or folders here", text_color=SECONDARY)
    drop = mi.Group(
        mi.Row(
            mi.Icon(download(), text_color=SECONDARY),
            drop_text,
            gap=mi.Spacing.SM,
            justify_content=mi.Justify.CENTER,
        ),
        a11y_label="Drop discs",
    )
    drop.accept_files(mi.FileDropFlags.FOLDERS, ["iso", "cue"])
    drop.files_dropped.connect(add_dropped)

    @drop.file_drop_hover_changed.connect
    def hover(over: bool) -> None:
        drop_text.text = (
            "Release to add" if over else "Drop .iso, .cue files or folders here"
        )

    return mi.Column(
        mi.Group(
            mi.Row(
                disc_icon,
                mi.Column(
                    mi.Text(
                        "Total Annihilation (1997)", text_style=mi.TextStyle.HEADLINE
                    ),
                    mi.Text("In the drive", text_color=ACCENT),
                    grow=1,
                ),
                mi.Button("Eject", icon=eject()),
                gap=mi.Spacing.LG,
                align_items=mi.Align.CENTER,
            ),
            title="CD drive",
        ),
        mi.Group(
            mi.Row(
                floppy_icon,
                mi.Column(
                    mi.Text("Empty", text_style=mi.TextStyle.HEADLINE),
                    mi.Text("No disk in the drive", text_color=SECONDARY),
                    grow=1,
                ),
                insert,
                gap=mi.Spacing.LG,
                align_items=mi.Align.CENTER,
            ),
            title="Floppy drive",
        ),
        mi.Row(
            mi.Text("Drive icon size"),
            size,
            only,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(
            mi.Text("Library", text_style=mi.TextStyle.HEADLINE, grow=1),
            add_button,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        rows,
        drop,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
    )
