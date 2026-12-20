"""mitsuami.testing: an app driven as its user does, through MIMI_ROP_testing."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import mitsuami as mi
import ui
from mitsuami import testing as t


def test_nodes_are_found_as_a_screen_reader_finds_them() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(a11y_label="Name")
        save = mi.Button("Save")
        window = mi.Window("Test", mi.Column(mi.Text("Hello"), field, save))
        save.test_id = "save-button"
        yield
        seen.append(t.one(t.by_role(window, mi.A11yRole.BUTTON, "Save")) is save)
        seen.append(t.one(t.by_label(window, "Name")) is field)
        seen.append(t.one(t.by_test_id(window, "save-button")) is save)
        seen.append(t.accessible_name(t.one(t.by_text(window, "Hello"))))
        with pytest.raises(LookupError):
            t.one(t.by_text(window, "Nowhere"))
        state = t.accessible_state(save)
        seen.extend([state.role, state.shown, state.enabled])

    ui.run_steps(steps)
    assert seen == [True, True, True, "Hello", mi.A11yRole.BUTTON, True, True]


def test_acting_reaches_the_app_as_the_users_doing_would() -> None:
    heard: list[object] = []

    def steps() -> Iterator[None]:
        button = mi.Button("Count")
        button.clicked.connect(lambda: heard.append("clicked"))
        field = mi.TextInput(a11y_label="Name")
        field.text_changed.connect(lambda text: heard.append(text))
        mi.Window("Test", mi.Column(button, field))
        yield
        t.activate(button)
        t.enter(field, "Ada")

    ui.run_steps(steps)
    assert heard == ["clicked", "Ada"]


def test_menu_items_are_chosen_by_their_title() -> None:
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        button = mi.MenuButton(
            "File",
            menu=[
                mi.MenuItem("Open", lambda: chosen.append("open")),
                mi.MenuSeparator(),
                mi.Submenu(
                    "Recent", [mi.MenuItem("a.txt", lambda: chosen.append("a"))]
                ),
            ],
        )
        text = mi.Text("Here")
        text.context_menu = [mi.MenuItem("Copy", lambda: chosen.append("copy"))]
        mi.Window("Test", mi.Column(button, text))
        yield
        t.choose_menu_item(button, "a.txt")
        t.choose_menu_item(button, "Open")
        t.choose_context_menu_item(text, "Copy")
        with pytest.raises(LookupError):
            t.choose_menu_item(button, "Close")
        yield

    ui.run_steps(steps)
    assert chosen == ["a", "open", "copy"]


def test_a_sidebar_items_menu_is_chosen_by_both_titles() -> None:
    if mi.toolkit() == mi.Toolkit.QT:
        pytest.skip("Kirigami's sidebar items' menus: by the sidebar's own test")
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        sidebar = mi.Sidebar(
            sections=[
                mi.SidebarSection(
                    "Places",
                    [
                        mi.SidebarItem(
                            "Home",
                            menu=[mi.MenuItem("Open", lambda: chosen.append("h"))],
                        ),
                        mi.SidebarItem(
                            "Trash",
                            menu=[mi.MenuItem("Empty", lambda: chosen.append("t"))],
                        ),
                    ],
                )
            ],
        )
        window = mi.Window("Test", mi.Column(mi.Text("Content")), size=(300, 200))
        window.add(sidebar)
        yield
        t.choose_item_menu_item(sidebar, "Trash", "Empty")
        t.choose_item_menu_item(sidebar, "Home", "Open")
        yield

    ui.run_steps(steps)
    assert chosen == ["t", "h"]


def test_the_apps_windows_and_a_close_asked() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        first = mi.Window("First", mi.Text("One"))
        second = mi.Window("Second", mi.Text("Two"))
        asked: list[bool] = []
        second.close_requested.connect(lambda: asked.append(True))
        yield
        seen.append([w is first or w is second for w in t.windows()])
        seen.append(t.one(t.windows_titled("Second")) is second)
        t.request_close(second)
        yield
        seen.append(asked)

    ui.run_steps(steps)
    assert seen == [[True, True], True, [True]]


def test_scripted_requests_are_answered_by_title_and_path(tmp_path: Path) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Text("Requests"))
        alert = mi.show_alert("Save changes?", "", ["Save", "Discard"], window=window)
        yield
        request = t.take_request(mi.ScriptedRequestKind.ALERT)
        assert request is not None
        seen.extend([request.title, request.buttons, request.window is window])
        request.choose("Discard")
        with pytest.raises(RuntimeError):
            request.choose(0)
        opened = mi.open_files("Open", multiple=True)
        yield
        dialog = t.take_request(mi.ScriptedRequestKind.OPEN_FILE)
        assert dialog is not None
        dialog.open(tmp_path / "a.txt", tmp_path / "b.txt")
        trashed = mi.move_to_trash([tmp_path / "old.txt"])
        yield
        trash = t.take_request(mi.ScriptedRequestKind.TRASH)
        assert trash is not None
        seen.append(trash.paths)
        trash.answer()
        yield from ui.until(lambda: alert.done() and opened.done() and trashed.done())
        seen.extend([alert.result(), opened.result(), trashed.result()])
        seen.append(t.take_request(mi.ScriptedRequestKind.ALERT))

    ui.run_steps(steps, scripted=True)
    assert seen == [
        "Save changes?",
        ("Save", "Discard"),
        True,
        (tmp_path / "old.txt",),
        1,
        (tmp_path / "a.txt", tmp_path / "b.txt"),
        None,
        None,
    ]


def test_the_scripted_clipboard_notifications_menu_bar_and_tray() -> None:
    seen: list[object] = []
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Services"))
        t.set_clipboard_text("copied elsewhere")
        got = mi.get_clipboard_text()
        mi.show_notification("Done", "It's built.", id="build")
        mi.set_menu_bar(
            [mi.Submenu("File", [mi.MenuItem("New", lambda: chosen.append("new"))])]
        )
        mi.set_tray(
            title="Builder",
            tooltip="Idle",
            menu=[mi.MenuItem("Quit", lambda: chosen.append("quit"), enabled=False)],
        )
        yield from ui.until(got.done)
        seen.append(got.result())
        seen.append(t.notifications())
        seen.append(t.menu_bar_item("New").enabled)
        seen.append(t.tray_item("Quit").enabled)
        seen.append(t.tray())
        t.choose_menu_bar_item("New")
        yield
        yield

    ui.run_steps(steps, scripted=True)
    assert seen == [
        "copied elsewhere",
        [t.ScriptedNotification("build", "Done", "It's built.")],
        True,
        False,
        t.ScriptedTray(True, "Builder", "Idle"),
    ]
    assert chosen == ["new"]


def test_a_lists_rows_are_selected_as_the_user_does() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        view = mi.ListView(
            ["Ada", "Grace", "Linus"],
            build=mi.Text,
            selection_mode=mi.SelectionMode.MULTIPLE,
            height=160,
        )
        window = mi.Window("Test", mi.Column(view), size=(200, 200))
        yield from ui.until(lambda: t.by_role(window, mi.A11yRole.LIST_ITEM, "Linus"))
        t.select_row(t.one(t.by_role(window, mi.A11yRole.LIST_ITEM, "Ada")))
        t.add_row_to_selection(t.one(t.by_role(window, mi.A11yRole.LIST_ITEM, "Linus")))
        yield
        # In no order: each platform gives its own.
        seen.append(set(view.selected))

    ui.run_steps(steps)
    assert seen == [{"Ada", "Linus"}]
