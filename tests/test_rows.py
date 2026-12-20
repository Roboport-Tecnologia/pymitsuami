"""Lists, tables and trees: rows built from items as the platform shows
them."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import mitsuami as mi
import ui
from mitsuami import raw


@dataclass(frozen=True)
class Commit:
    sha: str
    subject: str


def shown(window: mi.Window, text: str) -> int:
    return len(ui.query(window, raw.MIMI_NODE_QUERY_KIND_TEXT_ROP, text))


def test_a_list_builds_its_items_rows() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        built: list[str] = []

        def row(name: str) -> mi.Node:
            built.append(name)
            return mi.Text(name)

        view = mi.ListView(["Ada", "Grace"], build=row, height=200)
        window = mi.Window("Test", mi.Column(view), size=(200, 240))
        yield
        yield from ui.until(lambda: shown(window, "Grace"))
        seen.append(("first", shown(window, "Ada"), shown(window, "Grace")))
        view.append("Linus")
        view.insert(0, "Barbara")
        yield
        yield from ui.until(lambda: shown(window, "Linus"))
        seen.append(
            ("added", view.items, shown(window, "Barbara"), shown(window, "Linus"))
        )
        rebuilt = len(built)
        view.remove("Grace")
        view.items = ["Barbara", "Ada", "Linus"]
        yield
        yield from ui.until(lambda: not shown(window, "Grace"))
        # Items that stayed kept their rows: none was built again.
        seen.append(("kept", len(built) == rebuilt, shown(window, "Grace")))

    ui.run_steps(steps)
    assert seen == [
        ("first", 1, 1),
        ("added", ("Barbara", "Ada", "Grace", "Linus"), 1, 1),
        ("kept", True, 0),
    ]


def test_a_lists_selection_both_ways() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        commits = [Commit("a1", "First"), Commit("b2", "Second")]
        view = mi.ListView(
            commits, build=lambda c: mi.Text(c.subject), key=lambda c: c.sha, height=120
        )
        changes: list[tuple[Commit, ...]] = []
        view.selection_changed.connect(changes.append)
        window = mi.Window("Test", mi.Column(view), size=(200, 160))
        yield
        view.selected = [commits[1]]
        seen.append(view.selected)
        # A refresh's new object for the same commit keeps its row.
        view.items = [Commit("a1", "First"), Commit("b2", "Second, amended")]
        yield
        yield from ui.until(
            lambda: ui.all_by_role(window, raw.MIMI_A11Y_ROLE_LIST_ITEM, "First")
        )
        row = ui.by_role(window, raw.MIMI_A11Y_ROLE_LIST_ITEM, "First")
        raw.mimiPerformA11yActionROP(
            row, raw.MIMI_A11Y_ACTION_SELECT_ROP, 0, raw.ffi.NULL
        )
        yield
        yield from ui.until(lambda: changes)
        seen.append(changes[-1] if changes else None)

    ui.run_steps(steps)
    assert seen == [(Commit("b2", "Second"),), (Commit("a1", "First"),)]


def test_a_table_builds_its_cells() -> None:
    seen: list[int] = []

    def steps() -> Iterator[None]:
        commits = [Commit("a1", "First"), Commit("b2", "Second")]
        view = mi.TableView(
            commits,
            columns=[mi.TableColumn("SHA", 60), mi.TableColumn("Subject")],
            build=lambda c, column: mi.Text(c.sha if column == 0 else c.subject),
            key=lambda c: c.sha,
            height=120,
        )
        window = mi.Window("Test", mi.Column(view), size=(300, 160))
        yield
        yield from ui.until(lambda: shown(window, "Second"))
        seen.extend([shown(window, "a1"), shown(window, "Second")])

    ui.run_steps(steps)
    assert seen == [1, 1]


def test_a_table_reads_its_sort_back() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        sortable = mi.TableColumnFlags.SORTABLE
        view = mi.TableView(
            [Commit("a1", "First")],
            columns=[mi.TableColumn("SHA", 60, sortable), mi.TableColumn("Subject")],
            build=lambda c, column: mi.Text(c.sha if column == 0 else c.subject),
            key=lambda c: c.sha,
            height=120,
        )
        mi.Window("Test", mi.Column(view), size=(300, 160))
        seen.append(view.sort)
        view.set_sort(0, mi.SortOrder.DESCENDING)
        seen.append(view.sort)
        view.clear_sort()
        seen.append(view.sort)
        yield

    ui.run_steps(steps)
    assert seen == [None, (0, mi.SortOrder.DESCENDING), None]


def test_a_tree_reads_children_when_opened() -> None:
    tree_of = {"src": ["main.py", "util.py"], "README": None}
    seen: list[object] = []

    def steps() -> Iterator[None]:
        asked: list[str] = []

        def children(name: str) -> list[str] | None:
            asked.append(name)
            return tree_of.get(name)

        view = mi.TreeView(
            ["src", "README"], build=mi.Text, children=children, height=160
        )
        opened: list[tuple[str, bool]] = []
        view.expanded_changed.connect(lambda item, open_: opened.append((item, open_)))
        window = mi.Window("Test", mi.Column(view), size=(200, 200))
        # The platform builds the rows as it lays the tree out: Qt may take
        # more than a tick.
        yield from ui.until(
            lambda: ui.all_by_role(window, raw.MIMI_A11Y_ROLE_TREE_ITEM, "src")
        )
        seen.append(shown(window, "main.py"))
        src = ui.by_role(window, raw.MIMI_A11Y_ROLE_TREE_ITEM, "src")
        raw.mimiPerformA11yActionROP(
            src, raw.MIMI_A11Y_ACTION_EXPAND_ROP, 0, raw.ffi.NULL
        )
        yield
        yield from ui.until(lambda: shown(window, "main.py"))
        seen.extend([opened, shown(window, "main.py"), view.expanded])

    ui.run_steps(steps)
    assert seen == [0, [("src", True)], 1, ("src",)]


def test_a_tree_forgets_the_items_it_no_longer_shows() -> None:
    # Roots set again let the rows that went go, with what was under them;
    # a root that stays keeps its children.
    tree_of = {"src": ["main.py"], "docs": ["intro.md"]}
    seen: list[object] = []

    def steps() -> Iterator[None]:
        view = mi.TreeView(
            ["src", "docs"],
            build=mi.Text,
            children=lambda name: tree_of.get(name),
            height=160,
        )
        mi.Window("Test", mi.Column(view), size=(200, 200))
        view.expanded = ["src", "docs"]
        yield
        for i in range(50):
            view.roots = ["src", f"new {i}"]
        seen.append(sorted(view._keys._items.values()))
        view.expanded = ["src"]
        seen.append(view.expanded)
        yield

    ui.run_steps(steps)
    assert seen == [["main.py", "new 49", "src"], ("src",)]


def test_a_lists_rows_added_and_removed() -> None:
    # Only the rows changed cross; one already in it, or not in it, is
    # refused before the library is asked.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        view = mi.ListView(["b"], build=mi.Text, height=120)
        mi.Window("Test", mi.Column(view), size=(200, 160))
        view.append("c", "d")
        view.insert(0, "a")
        view.remove("c")
        seen.append(view.items)
        for call in (lambda: view.insert(1, "b"), lambda: view.remove("z")):
            try:
                call()
            except ValueError:
                seen.append("refused")
        seen.extend([view.items, sorted(view._keys._items.values())])
        yield

    ui.run_steps(steps)
    assert seen == [
        ("a", "b", "d"),
        "refused",
        "refused",
        ("a", "b", "d"),
        ["a", "b", "d"],
    ]


def test_a_rows_nodes_are_in_their_views_window() -> None:
    # A row's container is the library's, but in its view's window: the
    # row's nodes say so, and hear when the view moves to another.
    heard: list[object] = []
    built: list[mi.Node] = []
    seen: list[object] = []

    def build(name: str) -> mi.Node:
        text = mi.Text(name)
        text.window_changed.connect(heard.append)
        built.append(text)
        return text

    def steps() -> Iterator[None]:
        view = mi.ListView(["Ada"], build=build, height=120)
        holder = mi.Column(view)
        first = mi.Window("First", holder, size=(200, 160))
        yield from ui.until(lambda: built)
        yield
        seen.extend([built[0].window is first, heard == [first]])
        other = mi.Column()
        second = mi.Window("Second", other, size=(200, 160))
        other.add(view)
        seen.append(heard[-1] is second)

    ui.run_steps(steps)
    assert seen == [True, True, True]
