"""Tree: mitsuami's examples/tree.rs.

- The two styles: edge to edge, as in a sidebar, and framed, as inside a
  form. The platform draws the disclosures and indents the levels.
- A playground: open and close folders (the disclosure, the platform's
  keys, or the buttons, through the app's set of open rows), add a file to
  the selected folder, activate a row (double-click or Return), open a
  folder whose files take a moment to read (the platform's spinner shows
  meanwhile), and drag rows: onto a folder to put them in it, between rows
  to put them there. A drag resting on a closed folder opens it. The tree
  shows nothing moved until the app moves its data, as here.
- "Select several rows" switches between selecting several rows, the
  platform's way (a click selects one, Shift a range, Command or Control
  adds one), and one at a time; a drag then moves the selection, or the
  one row.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

import mitsuami as mi
from showcase.common import caption, section
from showcase.common import page as page_of


@dataclass
class Entry:
    """A file or a folder; a folder's files are a list, empty or not."""

    path: str
    kids: list[Entry] | None = None

    @property
    def name(self) -> str:
        return self.path.rsplit("/", 1)[-1]


def file(path: str) -> Entry:
    return Entry(path)


def folder(path: str, kids: list[Entry]) -> Entry:
    return Entry(path, kids)


def project() -> list[Entry]:
    return [
        folder(
            "src",
            [
                file("src/main.rs"),
                folder(
                    "src/ui",
                    [
                        file("src/ui/button.rs"),
                        file("src/ui/list.rs"),
                        file("src/ui/tree.rs"),
                    ],
                ),
                file("src/app.rs"),
            ],
        ),
        folder("docs", [file("docs/guide.md"), file("docs/faq.md")]),
        folder("assets", []),
        file("Cargo.toml"),
        file("README.md"),
    ]


def path_of(entry: Entry) -> str:
    return entry.path


def row(entry: Entry) -> mi.Node:
    return mi.Row(mi.Text(entry.name), padding=mi.Spacing.XS)


def project_tree(style: mi.ListStyle) -> mi.TreeView[Entry]:
    tree = mi.TreeView(
        project(),
        build=row,
        children=lambda e: e.kids,
        key=path_of,
        list_style=style,
        height=180,
        grow=1,
    )
    tree.expanded = [e for e in tree.roots if e.path == "src"]
    return tree


def gallery() -> mi.Node:
    return section(
        "Styles",
        mi.Row(
            mi.Column(
                caption("Plain"),
                project_tree(mi.ListStyle.PLAIN),
                gap=mi.Spacing.SM,
                grow=1,
            ),
            mi.Column(
                caption("Framed"),
                project_tree(mi.ListStyle.FRAMED),
                gap=mi.Spacing.SM,
                grow=1,
            ),
            gap=mi.Spacing.LG,
        ),
    )


def walk(entries: Iterable[Entry]) -> Iterator[Entry]:
    """Every entry, each folder before what's in it."""
    for entry in entries:
        yield entry
        if entry.kids is not None:
            yield from walk(entry.kids)


def folders(entries: list[Entry]) -> list[str]:
    """Every folder's path, all the way down."""
    return [e.path for e in walk(entries) if e.kids is not None]


def add_to(entries: list[Entry], path: str, name: str) -> None:
    """Adds a file to the folder at `path`."""
    for entry in walk(entries):
        if entry.kids is not None and entry.path == path:
            entry.kids.append(file(f"{path}/{name}"))
            return


def parent_of(path: str) -> str | None:
    """The folder a path is in, None at the top."""
    return path.rsplit("/", 1)[0] if "/" in path else None


def take(entries: list[Entry], path: str) -> Entry | None:
    """Takes the entry at `path` out of the tree."""
    for i, entry in enumerate(entries):
        if entry.path == path:
            return entries.pop(i)
    for entry in entries:
        if entry.kids is not None and (found := take(entry.kids, path)) is not None:
            return found
    return None


def rebase(entry: Entry, parent: str | None) -> Entry:
    """The entry, and everything in it, as it is in `parent`: its paths
    change."""
    path = entry.name if parent is None else f"{parent}/{entry.name}"
    kids = None if entry.kids is None else [rebase(k, path) for k in entry.kids]
    return Entry(path, kids)


def rows_of(entries: list[Entry], parent: str | None) -> list[Entry] | None:
    """The rows of the folder at `parent` (the top rows for None)."""
    if parent is None:
        return entries
    for entry in walk(entries):
        if entry.path == parent:
            return entry.kids
    return None


def move_entries(
    entries: list[Entry], paths: list[str], drop: mi.RowDrop, target: str | None
) -> list[tuple[str, str]]:
    """Moves the entries at `paths` where they were dropped: into a folder
    dropped onto (only folders take drops onto them), before a row, or at
    the end of the top rows. Returns each moved path's new one."""
    if drop == mi.RowDrop.ONTO_ROW and target in folders(entries):
        parent, before = target, None
    elif target is not None and drop != mi.RowDrop.AT_END:
        parent, before = parent_of(target), target
    else:
        parent, before = None, None
    moved: list[Entry] = []
    renamed: list[tuple[str, str]] = []
    for path in paths:
        if before == path:
            continue
        entry = take(entries, path)
        if entry is not None:
            entry = rebase(entry, parent)
            renamed.append((path, entry.path))
            moved.append(entry)
    rows = rows_of(entries, parent)
    if rows is not None:
        at = next((i for i, e in enumerate(rows) if e.path == before), len(rows))
        rows[at:at] = moved
    return renamed


def renamed(path: str, moves: list[tuple[str, str]]) -> str:
    """A path, after the moves: a moved entry's, or one inside it."""
    for old, new in moves:
        if path == old:
            return new
        if path.startswith(f"{old}/"):
            return f"{new}/{path[len(old) + 1 :]}"
    return path


# The remote folders, and how long each takes to read, as a folder on a
# network share does: one quicker than the tree's spinner waits, which shows
# none, and one slow.
REMOTES = [("fast remote", 0.3), ("slow remote", 3.0)]


def remote(path: str) -> bool:
    """Whether a path is in a remote folder, or is one: not ours to change."""
    return any(path == name or path.startswith(f"{name}/") for name, _ in REMOTES)


def playground() -> mi.Node:
    """A tree to open and close, add to, activate and drag rows in, with
    folders read as they open."""
    entries = project()
    activated: str | None = None
    next_file = 1
    # Each remote folder's files, once read, and the folders being read: a
    # folder is read the first time it opens.
    read: dict[str, list[Entry]] = {}
    reading: set[str] = set()

    def roots() -> list[Entry]:
        return [folder(name, read.get(name, [])) for name, _ in REMOTES] + entries

    def children(e: Entry) -> list[Entry] | None:
        if any(e.path == name for name, _ in REMOTES):
            return read.get(e.path, [])
        return e.kids

    tree = mi.TreeView(
        roots(),
        build=row,
        children=children,
        key=path_of,
        move=mi.RowMoveFlags.ONTO_ROWS | mi.RowMoveFlags.BETWEEN_ROWS,
        selection_mode=mi.SelectionMode.MULTIPLE,
        list_style=mi.ListStyle.FRAMED,
        height=220,
    )
    status = caption("")
    add = mi.Button("Add a file to the folder", enabled=False)

    def by_path(paths: list[str]) -> list[Entry]:
        index = {e.path: e for e in walk(roots())}
        return [index[p] for p in paths if p in index]

    def update() -> None:
        selected = tree.selected
        first = selected[0].path if selected else "nothing"
        add.enabled = bool(selected) and selected[0].path in folders(entries)
        last = activated or "none"
        status.text = (
            f"{len(tree.expanded)} open; selected: {first}; last activated: {last}. "
            "Drag rows onto a folder, or between rows."
        )

    def refresh() -> None:
        """The tree, after the data changed: its roots, and every folder's
        files."""
        tree.roots = roots()
        for entry in walk(tree.roots):
            if entry.kids is not None:
                tree.refresh(entry)

    def start_reading(entry: Entry, seconds: float) -> None:
        name = entry.path
        if name in reading or name in read:
            return
        reading.add(name)
        # The platform's spinner shows where its disclosure is, after half
        # a second.
        tree.set_loading(entry, True)

        def done() -> None:
            read[name] = [file(f"{name}/report {n}.pdf") for n in range(1, 4)]
            reading.discard(name)
            if not tree.is_destroyed:
                tree.refresh(folder(name, read[name]))
                tree.set_loading(entry, False)

        mi.after(seconds, done)

    @tree.expanded_changed.connect
    def opened(entry: Entry, expanded: bool) -> None:
        for name, seconds in REMOTES:
            if expanded and entry.path == name:
                start_reading(entry, seconds)
        update()

    def open_all() -> None:
        tree.expanded = by_path([name for name, _ in REMOTES] + folders(entries))
        for name, seconds in REMOTES:
            for entry in by_path([name]):
                start_reading(entry, seconds)
        update()

    def close_all() -> None:
        tree.expanded = []
        update()

    @add.clicked.connect
    def add_file() -> None:
        nonlocal next_file
        selected = tree.selected
        if not selected:
            return
        path = selected[0].path
        add_to(entries, path, f"new {next_file}.txt")
        next_file += 1
        open_paths = [e.path for e in tree.expanded]
        refresh()
        # The folder opens to show it.
        if path not in open_paths:
            open_paths.append(path)
        tree.expanded = by_path(open_paths)
        update()

    @tree.activated.connect
    def activate(entry: Entry) -> None:
        nonlocal activated
        activated = entry.path
        update()

    @tree.rows_moved.connect
    def moved(rows: tuple[Entry, ...], drop: mi.RowDrop, target: Entry | None) -> None:
        # The remote folders aren't ours to change.
        to = target.path if target is not None else None
        into_remote = drop != mi.RowDrop.AT_END and to is not None and remote(to)
        paths = [e.path for e in rows if not remote(e.path)]
        if into_remote or not paths:
            return
        open_paths = [e.path for e in tree.expanded]
        selected = [e.path for e in tree.selected]
        moves = move_entries(entries, paths, drop, to)
        refresh()
        # Open folders and the selection follow them.
        tree.expanded = by_path([renamed(p, moves) for p in open_paths])
        tree.selected = by_path([renamed(p, moves) for p in selected])
        update()

    def several(on: bool) -> None:
        tree.selection_mode = (
            mi.SelectionMode.MULTIPLE if on else mi.SelectionMode.SINGLE
        )

    tree.selection_changed.connect(lambda _: update())
    update()
    return section(
        "Try it",
        mi.Row(
            mi.Button("Open all", on_clicked=open_all),
            mi.Button("Close all", on_clicked=close_all),
            add,
            mi.Switch("Select several rows", checked=True, on_toggled=several),
            gap=mi.Spacing.SM,
        ),
        tree,
        status,
    )


def page() -> mi.Node:
    return mi.ScrollView(page_of(gallery(), playground()))
