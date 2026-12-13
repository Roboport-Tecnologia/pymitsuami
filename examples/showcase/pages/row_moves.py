"""Moving rows: mitsuami's examples/row_moves.rs.

- Groups: repositories under groups, as SourceGit's welcome page has
  them. Drag a repository onto a group to put it in, onto another
  repository to put it in that one's group, or onto the empty part of the
  list to take it out of every group. The list takes drops onto rows only
  (`RowMoveFlags.ONTO_ROWS`): between two rows lands on one.
- Playlist: songs that reorder. Drag one between two others, or to the
  empty part for the end. The list takes drops between rows only
  (`RowMoveFlags.BETWEEN_ROWS`): onto a song lands before it.
- Select several songs and drag one to move them all, as each platform
  drags a selection.
- Repositories in a group are indented as the platform indents a tree's
  levels (`Spacing.INDENT`).
- Rows don't animate in on WinUI (`RowsCreateFlags.NO_ROW_ANIMATIONS`),
  so a moved row just takes its place.
- Dragging isn't reachable from the keyboard or a screen reader, so Move
  Up and Move Down move the selected song too.
"""

from __future__ import annotations

from dataclasses import dataclass

import mitsuami as mi
from showcase.common import per_toolkit

SECONDARY = mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)
GROUPS = ["Work", "Personal"]
NONE = mi.Length.points(0)


@dataclass(frozen=True)
class Group:
    name: str


@dataclass(frozen=True)
class Repository:
    name: str
    group: str | None


type Entry = Group | Repository


def rows(repositories: dict[str, str | None]) -> list[Entry]:
    """The rows the groups list shows: each group and its repositories
    under it, then the repositories in none."""
    entries: list[Entry] = []
    for group in GROUPS:
        entries.append(Group(group))
        entries += [Repository(n, g) for n, g in repositories.items() if g == group]
    entries += [Repository(n, None) for n, g in repositories.items() if g is None]
    return entries


def no_animations() -> mi.RowsCreateFlags:
    """Moved rows just take their new places: XAML's list view slid and
    faded every row in again after each move."""
    return per_toolkit(
        macos=mi.RowsCreateFlags.NONE,
        gtk=mi.RowsCreateFlags.NONE,
        kde=mi.RowsCreateFlags.NONE,
        windows=mi.RowsCreateFlags.NO_ROW_ANIMATIONS,
    )


def padded(child: mi.Node) -> mi.Row:
    return mi.Row(child, padding=mi.Edges.symmetric(mi.Spacing.XS, mi.Spacing.MD))


def groups() -> mi.Node:
    repositories: dict[str, str | None] = {
        "mitsuami": "Work",
        "sourcegit": "Work",
        "2ksbox": "Personal",
        "dotfiles": None,
    }
    status = mi.Text("Drag a repository onto a group.", text_color=SECONDARY)
    # Each repository's shown name: its indent follows its group, as Rust's
    # row does, since a row stays while its key does.
    names: dict[str, mi.Text] = {}

    def indent(name: str) -> mi.Edges:
        # Rust's margin_start: the start side only.
        indented = repositories[name] is not None
        return mi.Edges.sides(start=mi.Spacing.INDENT if indented else 0)

    def build(entry: Entry) -> mi.Node:
        if isinstance(entry, Group):
            return padded(mi.Text(entry.name, font_weight=mi.FontWeight.BOLD))
        text = mi.Text(entry.name, margin=indent(entry.name))
        names[entry.name] = text
        return padded(text)

    view = mi.ListView(
        rows(repositories),
        build=build,
        key=lambda e: e.name,
        move=mi.RowMoveFlags.ONTO_ROWS,
        flags=no_animations(),
        list_style=mi.ListStyle.FRAMED,
        grow=1,
    )

    @view.rows_moved.connect
    def moved(
        entries: tuple[Entry, ...], drop: mi.RowDrop, target: Entry | None
    ) -> None:
        # Onto a group: into it; onto a repository: into its group; the
        # empty part: out of every group.
        if drop == mi.RowDrop.ONTO_ROW and isinstance(target, Group):
            group = target.name
        elif drop == mi.RowDrop.ONTO_ROW and isinstance(target, Repository):
            group = repositories[target.name]
        else:
            group = None
        moving = [e.name for e in entries if isinstance(e, Repository)]
        for name in moving:
            repositories[name] = group
        view.items = rows(repositories)
        for name, text in names.items():
            if not text.is_destroyed:
                text.margin = indent(name)
        status.text = f"Moved {', '.join(moving)} to {group or 'no group'}"

    return mi.Column(
        mi.Text("Groups", text_style=mi.TextStyle.HEADLINE),
        view,
        status,
        gap=mi.Spacing.SM,
        grow=1,
    )


def playlist() -> mi.Node:
    songs = ["Intro", "Blue Train", "So What", "Naima", "Take Five"]
    view = mi.ListView(
        songs,
        build=lambda song: padded(mi.Text(song)),
        selection_mode=mi.SelectionMode.MULTIPLE,
        move=mi.RowMoveFlags.BETWEEN_ROWS,
        flags=no_animations(),
        list_style=mi.ListStyle.FRAMED,
        grow=1,
    )
    up = mi.Button("Move Up", enabled=False)
    down = mi.Button("Move Down", enabled=False)

    @view.rows_moved.connect
    def moved(moving: tuple[str, ...], drop: mi.RowDrop, target: str | None) -> None:
        rest = [s for s in songs if s not in moving]
        at = rest.index(target) if target in rest else len(rest)
        songs[:] = rest[:at] + list(moving) + rest[at:]
        view.items = songs

    def step(down: bool) -> None:
        """The keyboard's way: the selected songs one step up or down."""
        chosen = view.selected
        order = [i for i, s in enumerate(songs) if s in chosen]
        if down:
            order.reverse()
        for i in order:
            j = i + 1 if down else i - 1
            if 0 <= j < len(songs) and songs[j] not in chosen:
                songs[i], songs[j] = songs[j], songs[i]
        view.items = songs

    @view.selection_changed.connect
    def selected(chosen: tuple[str, ...]) -> None:
        up.enabled = down.enabled = bool(chosen)

    up.clicked.connect(lambda: step(False))
    down.clicked.connect(lambda: step(True))
    return mi.Column(
        mi.Text("Playlist", text_style=mi.TextStyle.HEADLINE),
        view,
        mi.Row(up, down, gap=mi.Spacing.SM),
        gap=mi.Spacing.SM,
        grow=1,
    )


def page() -> mi.Node:
    return mi.Row(
        groups(),
        playlist(),
        padding=mi.Spacing.XL,
        gap=mi.Spacing.XL,
        align_items=mi.Align.STRETCH,
        grow=1,
    )
