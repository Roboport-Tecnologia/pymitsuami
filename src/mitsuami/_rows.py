"""Lists, tables and trees: items, and the row each is built into as the
platform shows it.

Each item gets a row key (a uint64) while it stays: an item is the same
as another by its key function's value (the item itself by default), so a
refresh's new object for the same thing keeps its row, and its row's
nodes, and the views give the newest object. The platform asks for a row's
nodes as it shows it (the build callbacks) and lets them go as it scrolls
them away (each node's NODE_DESTROYED).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Unpack, cast, override

from mitsuami.raw import ffi, lib

from ._core import (
    APP,
    HAND_WRITTEN_EVENTS,
    KIND_CLASSES,
    READERS,
    NodeCore,
    _settle,
    key,
    path_bytes,
    utf8,
    verify_access,
)
from ._enums import RowDrop, RowMoveFlags, RowsCreateFlags, SortOrder, TableColumnFlags
from ._errors import check
from ._nodes import (
    Node,
    _ListView,
    _ListViewOptions,
    _TableView,
    _TableViewOptions,
    _TreeView,
    _TreeViewOptions,
)
from ._signal import Signal, ran

type CData = Any


class _Keys[T]:
    """Each item's row key, while it stays."""

    def __init__(self, key: Callable[[T], Hashable] | None) -> None:
        self._key_of: Callable[[T], Hashable] = key if key is not None else _itself
        self._keys: dict[Hashable, int] = {}
        self._items: dict[int, T] = {}
        self._next = 1  # 0 is no row: a drop at the end's target.

    def key(self, item: T) -> int:
        identity = self._key_of(item)
        row = self._keys.get(identity)
        if row is None:
            row = self._next
            self._next += 1
            self._keys[identity] = row
        # The newest object for the same thing is the one the view gives.
        self._items[row] = item
        return row

    def keys(self, items: Iterable[T]) -> list[int]:
        rows = [self.key(item) for item in items]
        if len(set(rows)) != len(rows):
            raise ValueError("two items are the same row: give the view a key function")
        return rows

    def item(self, row: int) -> T:
        return self._items[row]

    def find(self, item: T) -> int | None:
        """Its row, if it has one, without giving it one."""
        return self._keys.get(self._key_of(item))

    def forget(self, rows: Iterable[int]) -> None:
        """Forgets these rows' items: they left the view."""
        for row in rows:
            if row in self._items:
                self._keys.pop(self._key_of(self._items.pop(row)), None)

    def items_of(self, rows: Iterable[int]) -> tuple[T, ...]:
        """The items of these rows, those it knows."""
        items = self._items
        return tuple(items[row] for row in rows if row in items)

    def has(self, row: int) -> bool:
        return row in self._items

    def keep_only(self, rows: Iterable[int]) -> None:
        """Forgets the items not in the view any more."""
        kept = set(rows)
        for row in [r for r in self._items if r not in kept]:
            del self._items[row]
        self._keys = {k: r for k, r in self._keys.items() if r in kept}


def _itself(item: object) -> Hashable:
    return cast(Hashable, item)


def _unpack(rows: CData, count: int) -> list[int]:
    """Row keys the library wrote, at once."""
    keys = ffi.unpack(rows, count)
    assert isinstance(keys, list)
    return cast("list[int]", keys)  # A MimiRowKey array unpacks to ints.


def _array(rows: Sequence[int]) -> CData:
    return ffi.new("MimiRowKey[]", list(rows)) if rows else ffi.NULL


class RowsMixin[T](NodeCore):
    """What lists, tables and trees share: their items' keys, selection,
    activation, moving rows, and the files rows carry."""

    _keys: _Keys[T]

    def _init_rows(self, key: Callable[[T], Hashable] | None) -> None:
        self._keys = _Keys(key)

    # ── Selection, activation, moves ────────────────────────────────────────

    @property
    def selected(self) -> tuple[T, ...]:
        """The items selected now, by the user or the app."""
        count: CData = ffi.new("uint32_t *")
        check(
            lib.mimiGetRowSelection(self.handle, 0, count, ffi.NULL),
            "mimiGetRowSelection",
        )
        rows = ffi.new("MimiRowKey[]", count[0])
        check(
            lib.mimiGetRowSelection(self.handle, count[0], count, rows),
            "mimiGetRowSelection",
        )
        return self._keys.items_of(_unpack(rows, count[0]))

    @selected.setter
    def selected(self, items: Sequence[T]) -> None:
        rows = [self._keys.key(item) for item in items]
        check(
            lib.mimiSetRowSelection(self.handle, len(rows), _array(rows)),
            "mimiSetRowSelection",
        )

    @property
    def selection_changed(self) -> Signal[[tuple[T, ...]]]:
        """The user changed which items are selected: those selected now."""
        return cast("Signal[[tuple[T, ...]]]", self._signal("selection_changed"))

    @property
    def activated(self) -> Signal[[T]]:
        """The user activated an item: a double click, or Return."""
        return cast("Signal[[T]]", self._signal("activated"))

    @property
    def rows_moved(self) -> Signal[[tuple[T, ...], RowDrop, T | None]]:
        """The user dragged items: where they were dropped (onto or before
        the target, or at the end, with no target). Their order is the
        app's to change."""
        return cast(
            "Signal[[tuple[T, ...], RowDrop, T | None]]", self._signal("rows_moved")
        )

    def scroll_to_item(self, item: T) -> None:
        """Scrolls just enough to show the item's row."""
        check(lib.mimiScrollToRow(self.handle, self._keys.key(item)), "mimiScrollToRow")

    def set_row_files(self, files: Sequence[tuple[T, str | os.PathLike[str]]]) -> None:
        """What dragging rows out of the app carries: a file or folder for
        each item."""
        rows = [self._keys.key(item) for item, _ in files]
        keep = [ffi.new("char[]", path_bytes(path)) for _, path in files]
        paths = ffi.new("const char *[]", keep) if keep else ffi.NULL
        check(
            lib.mimiSetRowFiles(self.handle, len(rows), _array(rows), paths),
            "mimiSetRowFiles",
        )

    def _row_event(self, event: CData) -> None:
        values = READERS[event.type](event)
        kind = event.type
        if kind == lib.MIMI_TYPE_EVENT_DATA_ROW_SELECTION_CHANGED:
            (rows,) = values
            items = tuple(
                self._keys.item(r)
                for r in cast("tuple[int, ...]", rows)
                if self._keys.has(r)
            )
            self._emit("selection_changed", items)
        elif kind == lib.MIMI_TYPE_EVENT_DATA_ROW_ACTIVATED:
            (row,) = values
            if self._keys.has(cast(int, row)):
                self._emit("activated", self._keys.item(cast(int, row)))
        elif kind == lib.MIMI_TYPE_EVENT_DATA_ROWS_MOVED:
            rows, drop, target = values
            moved = tuple(
                self._keys.item(r)
                for r in cast("tuple[int, ...]", rows)
                if self._keys.has(r)
            )
            target_row = cast(int, target)
            onto = self._keys.item(target_row) if self._keys.has(target_row) else None
            self._emit("rows_moved", moved, RowDrop(cast(int, drop)), onto)
        else:
            self._more_row_event(event, values)

    def _more_row_event(self, event: CData, values: tuple[object, ...]) -> None:
        """A view's own row events: a table's sort, a tree's opening."""

    def _emit(self, name: str, *values: object) -> None:
        signal = self._signals.get(name)
        if signal is not None:
            signal.emit(*values)

    def _build_into(self, container: CData, node: NodeCore) -> None:
        """A built row's node, put in the container the platform made for
        it. The container has no parent yet (the platform gives it one once
        the build returns), so it's held as the library's, not loose: a
        collection meanwhile would take the row's nodes and handlers."""
        row = NodeCore.adopt(container)
        row._row_of = self
        self._row_containers[key(row.handle)] = row
        _settle(row)
        row._add_children([node])


def _row_event(node: NodeCore, event: CData) -> None:
    if isinstance(node, RowsMixin):
        # A menu may read the rows selected, open or sorted by.
        ran()
        node._row_event(event)


for _event in (
    "MIMI_TYPE_EVENT_DATA_ROW_SELECTION_CHANGED",
    "MIMI_TYPE_EVENT_DATA_ROW_ACTIVATED",
    "MIMI_TYPE_EVENT_DATA_ROWS_MOVED",
    "MIMI_TYPE_EVENT_DATA_TABLE_SORT_CHANGED",
    "MIMI_TYPE_EVENT_DATA_TREE_ROW_EXPANDED_CHANGED",
):
    HAND_WRITTEN_EVENTS[getattr(lib, _event)] = _row_event


# ── Lists and tables: rows in order ─────────────────────────────────────────


class _OrderedRows[T](RowsMixin[T]):
    """A list's or a table's rows: items in order."""

    _order: list[int]
    # The rows in `_order`, to tell one in the view at once.
    _present: set[int]

    @property
    def items(self) -> tuple[T, ...]:
        """Its items, in order. Set again, the rows of items that stay keep
        their nodes."""
        return tuple(self._keys.item(r) for r in self._order)

    @items.setter
    def items(self, items: Iterable[T]) -> None:
        rows = self._keys.keys(items)
        check(lib.mimiSetRows(self.handle, len(rows), _array(rows)), "mimiSetRows")
        self._order = rows
        self._present = set(rows)
        self._keys.keep_only(rows)

    def insert(self, index: int, *items: T) -> None:
        """Puts items before the one at `index`: only they cross to the
        platform, as a log or a chat adds rows."""
        index = min(max(index, 0), len(self._order))
        if any(self._keys.find(item) in self._present for item in items):
            raise ValueError("an item inserted is in the view already")
        rows = self._keys.keys(items)
        check(
            lib.mimiInsertRows(self.handle, index, len(rows), _array(rows)),
            "mimiInsertRows",
        )
        self._order[index:index] = rows
        self._present.update(rows)

    def append(self, *items: T) -> None:
        """Adds items after the last."""
        self.insert(len(self._order), *items)

    def remove(self, *items: T) -> None:
        """Takes items out, with their rows. ValueError for one not in it."""
        found = [self._keys.find(item) for item in items]
        present = [row for row in found if row is not None and row in self._present]
        if len(present) != len(found):
            raise ValueError("an item removed isn't in the view")
        check(
            lib.mimiRemoveRows(self.handle, len(present), _array(present)),
            "mimiRemoveRows",
        )
        gone = set(present)
        if len(gone) <= 8:
            # A few, as a log or a chat drops them: list.remove's scan is C's.
            for row in gone:
                self._order.remove(row)
        else:
            self._order = [r for r in self._order if r not in gone]
        self._present -= gone
        self._keys.forget(gone)


class ListView[T](_ListView, _OrderedRows[T]):
    """The platform's own list: it scrolls, recycles and draws its rows,
    and has `build` make an item's row only as it shows it."""

    def __init__(
        self,
        items: Iterable[T] = (),
        *,
        build: Callable[[T], Node],
        key: Callable[[T], Hashable] | None = None,
        estimated_row_height: float = 0,
        move: RowMoveFlags = RowMoveFlags.NONE,
        flags: RowsCreateFlags = RowsCreateFlags.NONE,
        **options: Unpack[_ListViewOptions],
    ) -> None:
        instance = verify_access()
        info = ffi.new(
            "MimiListCreateInfo *",
            {
                "type": lib.MIMI_TYPE_LIST_CREATE_INFO,
                "moveFlags": int(move),
                "flags": int(flags),
                "estimatedRowHeight": estimated_row_height,
                "pfnBuildRow": lib.pymimi_cb_mimiBuildRowCallback,
            },
        )
        handle = ffi.new("MimiNode *")
        check(lib.mimiCreateList(instance, info, handle), "mimiCreateList")
        NodeCore.__init__(self, handle[0])
        self._init_rows(key)
        self._build = build
        self._order = []
        self._present = set()
        self.items = items
        self._configure(options)

    _build: Callable[[T], Node] | None = None


@dataclass(frozen=True, slots=True)
class TableColumn:
    """A table's column: its header's title, how wide it starts (0: as the
    platform makes it), and whether it takes the room left, fills its
    rows, or sorts."""

    title: str
    width: float = 0
    flags: TableColumnFlags = TableColumnFlags.NONE


class TableView[T](_TableView, _OrderedRows[T]):
    """The platform's own table, with a header over its columns: `build`
    makes an item's cell in a column, by index, as it shows the row."""

    def __init__(
        self,
        items: Iterable[T] = (),
        *,
        columns: Sequence[TableColumn],
        build: Callable[[T, int], Node],
        key: Callable[[T], Hashable] | None = None,
        estimated_row_height: float = 0,
        flags: RowsCreateFlags = RowsCreateFlags.NONE,
        **options: Unpack[_TableViewOptions],
    ) -> None:
        instance = verify_access()
        keep = [ffi.new("char[]", utf8(c.title)) for c in columns]
        columns_c = ffi.new(
            "MimiTableColumn[]",
            [
                {
                    "type": lib.MIMI_TYPE_TABLE_COLUMN,
                    "title": title,
                    "width": column.width,
                    "flags": int(column.flags),
                }
                for column, title in zip(columns, keep, strict=True)
            ],
        )
        info = ffi.new(
            "MimiTableCreateInfo *",
            {
                "type": lib.MIMI_TYPE_TABLE_CREATE_INFO,
                "flags": int(flags),
                "estimatedRowHeight": estimated_row_height,
                "columnCount": len(columns),
                "columns": columns_c,
                "pfnBuildCell": lib.pymimi_cb_mimiBuildCellCallback,
            },
        )
        handle = ffi.new("MimiNode *")
        check(lib.mimiCreateTable(instance, info, handle), "mimiCreateTable")
        NodeCore.__init__(self, handle[0])
        self._init_rows(key)
        self._build_cell = build
        self._columns: tuple[TableColumn, ...] = tuple(columns)
        self._order = []
        self._present = set()
        self.items = items
        self._configure(options)

    _build_cell: Callable[[T, int], Node] | None = None

    @property
    def columns(self) -> tuple[TableColumn, ...]:
        return self._columns

    def set_column_title(self, column: int, title: str) -> None:
        check(
            lib.mimiSetTableColumnTitle(self.handle, column, utf8(title)),
            "mimiSetTableColumnTitle",
        )
        old = self._columns[column]
        self._columns = (
            *self._columns[:column],
            TableColumn(title, old.width, old.flags),
            *self._columns[column + 1 :],
        )

    def set_sort(self, column: int, order: SortOrder) -> None:
        """Shows it sorted by a sortable column, without sorting anything:
        the order of `items` is the app's. `SortOrder.NONE` shows it
        unsorted (`clear_sort`)."""
        check(lib.mimiSetTableSort(self.handle, column, int(order)), "mimiSetTableSort")

    def clear_sort(self) -> None:
        """Shows it unsorted, as it starts."""
        self.set_sort(0, SortOrder.NONE)

    @property
    def sort(self) -> tuple[int, SortOrder] | None:
        """How it's sorted now, as `set_sort` set it or the user chose by a
        header: its column and order, or None while it's unsorted, as it
        starts."""
        is_sorted = ffi.new("MimiBool32 *")
        column = ffi.new("uint32_t *")
        order = ffi.new("MimiSortOrder *")
        check(
            lib.mimiGetTableSort(self.handle, is_sorted, column, order),
            "mimiGetTableSort",
        )
        return (int(column[0]), SortOrder(int(order[0]))) if is_sorted[0] else None

    @property
    def sort_changed(self) -> Signal[[int, SortOrder]]:
        """The user pressed a sortable column's header: its index, and the
        order. Sort `items` to match."""
        return cast("Signal[[int, SortOrder]]", self._signal("sort_changed"))

    @override
    def _more_row_event(self, event: CData, values: tuple[object, ...]) -> None:
        if event.type == lib.MIMI_TYPE_EVENT_DATA_TABLE_SORT_CHANGED:
            column, order = values
            self._emit("sort_changed", column, SortOrder(cast(int, order)))


# ── Trees ───────────────────────────────────────────────────────────────────


class TreeView[T](_TreeView, RowsMixin[T]):
    """The platform's own tree: it draws the disclosures and indents the
    levels. `children` gives an item's children, or None for one that
    doesn't open; it's asked when the user first opens an item."""

    def __init__(
        self,
        roots: Iterable[T] = (),
        *,
        build: Callable[[T], Node],
        children: Callable[[T], Sequence[T] | None],
        key: Callable[[T], Hashable] | None = None,
        estimated_row_height: float = 0,
        move: RowMoveFlags = RowMoveFlags.NONE,
        flags: RowsCreateFlags = RowsCreateFlags.NONE,
        **options: Unpack[_TreeViewOptions],
    ) -> None:
        instance = verify_access()
        info = ffi.new(
            "MimiTreeCreateInfo *",
            {
                "type": lib.MIMI_TYPE_TREE_CREATE_INFO,
                "moveFlags": int(move),
                "flags": int(flags),
                "estimatedRowHeight": estimated_row_height,
                "pfnBuildRow": lib.pymimi_cb_mimiBuildRowCallback,
            },
        )
        handle = ffi.new("MimiNode *")
        check(lib.mimiCreateTree(instance, info, handle), "mimiCreateTree")
        NodeCore.__init__(self, handle[0])
        self._init_rows(key)
        self._build = build
        self._children_of = children
        self._roots: list[int] = []
        # The rows whose children were given: they're asked for once, and
        # keep them while they're in the tree.
        self._read: dict[int, list[int]] = {}
        self.roots = roots
        self._configure(options)

    _build: Callable[[T], Node] | None = None

    def _items_c(self, items: Sequence[T]) -> tuple[list[int], CData]:
        rows = self._keys.keys(items)
        opens = [self._children_of(item) is not None for item in items]
        array = (
            ffi.new(
                "MimiTreeItem[]",
                [
                    {
                        "type": lib.MIMI_TYPE_TREE_ITEM,
                        "key": row,
                        "flags": int(lib.MIMI_TREE_ITEM_OPENS_BIT) if open_ else 0,
                    }
                    for row, open_ in zip(rows, opens, strict=True)
                ],
            )
            if rows
            else ffi.NULL
        )
        return rows, array

    @property
    def roots(self) -> tuple[T, ...]:
        """Its top items. Set again, items that stay keep their rows."""
        return tuple(self._keys.item(r) for r in self._roots)

    @roots.setter
    def roots(self, items: Iterable[T]) -> None:
        roots = list(items)
        rows, array = self._items_c(roots)
        check(lib.mimiSetTreeRoots(self.handle, len(rows), array), "mimiSetTreeRoots")
        self._roots = rows
        self._forget_gone()

    def set_loading(self, item: T, loading: bool) -> None:
        """Says an item's children are being read (a folder on a network
        share): after half a second the platform's spinner shows where its
        disclosure is. Set it back once `refresh` has them."""
        check(
            lib.mimiSetTreeRowLoading(self.handle, self._keys.key(item), loading),
            "mimiSetTreeRowLoading",
        )

    def refresh(self, item: T) -> None:
        """Asks `children` again for an item's children, now."""
        self._give_children(self._keys.key(item))

    def _give_children(self, row: int) -> None:
        children = self._children_of(self._keys.item(row)) or ()
        rows, array = self._items_c(children)
        check(
            lib.mimiSetTreeChildren(self.handle, row, len(rows), array),
            "mimiSetTreeChildren",
        )
        self._read[row] = rows
        self._forget_gone()

    def _forget_gone(self) -> None:
        """Forgets the items of rows no longer in the tree: the library let
        them go with what was under them, so only the rows under the roots
        stay, with what was given them."""
        present: set[int] = set()
        stack = list(self._roots)
        while stack:
            row = stack.pop()
            if row not in present:
                present.add(row)
                stack.extend(self._read.get(row, ()))
        self._read = {r: c for r, c in self._read.items() if r in present}
        self._keys.keep_only(present)

    @property
    def expanded(self) -> tuple[T, ...]:
        """The items open now, by the user or the app."""
        count: CData = ffi.new("uint32_t *")
        check(
            lib.mimiGetTreeExpanded(self.handle, 0, count, ffi.NULL),
            "mimiGetTreeExpanded",
        )
        rows = ffi.new("MimiRowKey[]", count[0])
        check(
            lib.mimiGetTreeExpanded(self.handle, count[0], count, rows),
            "mimiGetTreeExpanded",
        )
        return self._keys.items_of(_unpack(rows, count[0]))

    @expanded.setter
    def expanded(self, items: Sequence[T]) -> None:
        rows = [self._keys.key(item) for item in items]
        for row in rows:
            if row not in self._read:
                self._give_children(row)
        check(
            lib.mimiSetTreeExpanded(self.handle, len(rows), _array(rows)),
            "mimiSetTreeExpanded",
        )

    @property
    def expanded_changed(self) -> Signal[[T, bool]]:
        """The user opened or closed an item."""
        return cast("Signal[[T, bool]]", self._signal("expanded_changed"))

    @override
    def _more_row_event(self, event: CData, values: tuple[object, ...]) -> None:
        if event.type == lib.MIMI_TYPE_EVENT_DATA_TREE_ROW_EXPANDED_CHANGED:
            row, expanded = values
            row = cast(int, row)
            if not self._keys.has(row):
                return
            if expanded and row not in self._read:
                # First opened: its children now.
                self._give_children(row)
            self._emit("expanded_changed", self._keys.item(row), bool(expanded))


# ── The build callbacks ─────────────────────────────────────────────────────


@ffi.def_extern(name="pymimi_cb_mimiBuildRowCallback")
def _on_build_row(view: CData, row: CData, key: int, user_data: CData) -> None:
    node = NodeCore.from_handle(view)
    try:
        if isinstance(node, (ListView, TreeView)) and node._build is not None:
            item = node._keys.item(int(key))
            node._build_into(row, node._build(item))
    except BaseException as error:
        # The platform asked: an exception can't go back to it.
        APP.fail(error)


@ffi.def_extern(name="pymimi_cb_mimiBuildCellCallback")
def _on_build_cell(
    table: CData, cell: CData, key: int, column: int, user_data: CData
) -> None:
    node = NodeCore.from_handle(table)
    try:
        if isinstance(node, TableView) and node._build_cell is not None:
            item = node._keys.item(int(key))
            node._build_into(cell, node._build_cell(item, int(column)))
    except BaseException as error:
        APP.fail(error)


KIND_CLASSES[lib.MIMI_NODE_KIND_LIST] = ListView
KIND_CLASSES[lib.MIMI_NODE_KIND_TABLE] = TableView
KIND_CLASSES[lib.MIMI_NODE_KIND_TREE] = TreeView
