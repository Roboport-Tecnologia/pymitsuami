"""Events a call turns on: keys, file drops, menus."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import ui

import mitsuami as mi
from mitsuami import raw

SAVE = mi.Shortcut("s", mi.ShortcutModifierFlags.PRIMARY)


def test_a_container_takes_its_keys() -> None:
    pressed: list[mi.Shortcut] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(a11y_label="Name")
        column = mi.Column(field, keys=[SAVE], on_key_pressed=pressed.append)
        window = mi.Window("Test", column, size=(200, 100))
        yield
        node = ui.query(window, raw.MIMI_NODE_QUERY_KIND_LABEL_ROP, "Name")[0]
        ui.focus(node)
        yield
        ui.press_key(column.handle, SAVE)
        yield

    ui.run_steps(steps)
    assert pressed == [SAVE]


def test_a_container_takes_dropped_files(tmp_path: Path) -> None:
    dropped = tmp_path / "notes.txt"
    dropped.write_text("hi")
    seen: list[object] = []

    def steps() -> Iterator[None]:
        target = mi.Column(mi.Text("Drop here"), height=80, a11y_label="Drop zone")
        target.accept_files(mi.FileDropFlags.ANY_FILE)
        target.file_drop_hover_changed.connect(lambda over: seen.append(("over", over)))
        target.files_dropped.connect(lambda paths: seen.append(("dropped", paths)))
        window = mi.Window("Test", mi.Column(target), size=(200, 100))
        yield
        node = ui.query(window, raw.MIMI_NODE_QUERY_KIND_LABEL_ROP, "Drop zone")[0]
        ui.drag_files(node, raw.MIMI_FILE_DRAG_ENTER_ROP, [str(dropped)])
        yield
        ui.drag_files(node, raw.MIMI_FILE_DRAG_DROP_ROP, [str(dropped)])
        yield

    ui.run_steps(steps)
    assert ("dropped", (dropped,)) in seen
    assert ("over", True) in seen


# A library bug: on GTK a key pressed through MIMI_ROP_testing that's a
# menu bar shortcut panics in mitsuami-core's menu_activate ("RefCell
# already borrowed") and aborts the process. Reported to libmitsuami
# (2026-12-13); docs/ARCHITECTURE.md §6.
@pytest.mark.skip(reason="mitsuami-core aborts pressing a menu bar shortcut (§6)")
def test_a_menu_bar_shortcut_chooses_its_item() -> None:
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(a11y_label="Name")
        window = mi.Window("Test", mi.Column(field), size=(200, 100))
        mi.set_menu_bar(
            [
                mi.Submenu(
                    "File",
                    [
                        mi.MenuItem("Save", lambda: chosen.append("save"), SAVE),
                        mi.SEPARATOR,
                        mi.MenuItem("Close", lambda: chosen.append("close")),
                    ],
                )
            ]
        )
        yield
        node = ui.query(window, raw.MIMI_NODE_QUERY_KIND_LABEL_ROP, "Name")[0]
        ui.focus(node)
        yield
        ui.press_key(window.handle, SAVE)
        yield

    ui.run_steps(steps)
    assert chosen == ["save"]


def test_choosing_a_context_menus_item_runs_its_action() -> None:
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        text = mi.Text("Right-click me")
        # Ids count the items in order, from 1, through submenus.
        text.set_menu(
            [
                mi.MenuItem("Copy", lambda: chosen.append("copy")),
                mi.SEPARATOR,
                mi.Submenu(
                    "More", [mi.MenuItem("Share", lambda: chosen.append("share"))]
                ),
            ]
        )
        window = mi.Window("Test", mi.Column(text), size=(200, 100))
        yield
        node = ui.by_text(window, "Right-click me")
        ui.act(node, raw.MIMI_A11Y_ACTION_CONTEXT_MENU_ITEM_ROP, 2)
        yield

    ui.run_steps(steps)
    assert chosen == ["share"]
