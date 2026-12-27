"""mitsuami.testing: an app driven as its user does, through MIMI_ROP_testing."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import mitsuami as mi
from mitsuami import testing as t


def test_nodes_are_found_as_a_screen_reader_finds_them(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
    assert seen == [True, True, True, "Hello", mi.A11yRole.BUTTON, True, True]


def test_acting_reaches_the_app_as_the_users_doing_would(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
    assert heard == ["clicked", "Ada"]


def test_a_click_reaches_a_box_that_hears_clicks(
    mitsuami_app: Callable[..., None],
) -> None:
    heard: list[str] = []
    refused: list[mi.Result] = []
    not_shown = mi.Result.ERROR_CALL_ORDER_INVALID

    def refusal(node: mi.Node) -> mi.Result:
        with pytest.raises(mi.MitsuamiError) as raised:
            t.click(node)
        return raised.value.result

    def steps() -> Iterator[None]:
        card = mi.Column(mi.Text("Card"))
        card.clicked.connect(lambda: heard.append("card"))
        group = mi.Group(mi.Text("Inside"))
        group.clicked.connect(lambda: heard.append("group"))
        deaf = mi.Column(mi.Text("Deaf"))
        button = mi.Button("Save")
        mi.Window("Test", mi.Column(card, group, deaf, button), size=(300, 300))
        yield
        # WinUI refuses input as at nodes not shown (CALL_ORDER_INVALID) until
        # XAML has loaded them, some steps after their state says shown.
        yield from t.until(lambda: refusal(button) != not_shown)
        t.click(card)
        t.click(group)
        # One that hears no clicks, and a control, which `activate` presses.
        refused.extend([refusal(deaf), refusal(button)])
        yield from t.until(lambda: len(heard) == 2)

    mitsuami_app(steps)
    assert heard == ["card", "group"]
    assert refused == [mi.Result.ERROR_FEATURE_UNSUPPORTED] * 2


def test_menu_items_are_chosen_by_their_title(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
    assert chosen == ["a", "open", "copy"]


def test_a_sidebar_items_menu_is_chosen_by_both_titles(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
    assert chosen == ["t", "h"]


def test_the_apps_windows_and_a_close_asked(mitsuami_app: Callable[..., None]) -> None:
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

    mitsuami_app(steps)
    assert seen == [[True, True], True, [True]]


def test_scripted_requests_are_answered_by_title_and_path(
    mitsuami_app: Callable[..., None], tmp_path: Path
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Text("Requests"))
        alert = mi.show_alert("Save changes?", "", ["Save", "Discard"], window=window)
        request = yield from t.next_request(mi.ScriptedRequestKind.ALERT)
        seen.extend([request.title, request.buttons, request.window is window])
        request.choose("Discard")
        with pytest.raises(RuntimeError):
            request.choose(0)
        opened = mi.open_files("Open", multiple=True)
        dialog = yield from t.next_request(mi.ScriptedRequestKind.OPEN_FILE)
        dialog.open(tmp_path / "a.txt", tmp_path / "b.txt")
        trashed = mi.move_to_trash([tmp_path / "old.txt"])
        trash = yield from t.next_request(mi.ScriptedRequestKind.TRASH)
        seen.append(trash.paths)
        trash.answer()
        yield from t.until(lambda: alert.done() and opened.done() and trashed.done())
        seen.extend([alert.result(), opened.result(), trashed.result()])
        seen.append(t.take_request(mi.ScriptedRequestKind.ALERT))

    mitsuami_app(steps, scripted=True)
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


def test_the_scripted_clipboard_notifications_menu_bar_and_tray(
    mitsuami_app: Callable[..., None],
) -> None:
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
        yield from t.until(got.done)
        seen.append(got.result())
        seen.append(t.notifications())
        seen.append(t.menu_bar_item("New").enabled)
        seen.append(t.tray_item("Quit").enabled)
        seen.append(t.tray())
        t.choose_menu_bar_item("New")
        yield
        yield

    mitsuami_app(steps, scripted=True)
    assert seen == [
        "copied elsewhere",
        [t.ScriptedNotification("build", "Done", "It's built.")],
        True,
        False,
        t.ScriptedTray(True, "Builder", "Idle"),
    ]
    assert chosen == ["new"]


def test_a_lists_rows_are_selected_as_the_user_does(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        view = mi.ListView(
            ["Ada", "Grace", "Linus"],
            build=mi.Text,
            selection_mode=mi.SelectionMode.MULTIPLE,
            height=160,
        )
        window = mi.Window("Test", mi.Column(view), size=(200, 200))
        yield from t.until(lambda: t.by_role(window, mi.A11yRole.LIST_ITEM, "Linus"))
        t.select_row(t.one(t.by_role(window, mi.A11yRole.LIST_ITEM, "Ada")))
        t.add_row_to_selection(t.one(t.by_role(window, mi.A11yRole.LIST_ITEM, "Linus")))
        yield
        # In no order: each platform gives its own.
        seen.append(set(view.selected))

    mitsuami_app(steps)
    assert seen == [{"Ada", "Linus"}]


def test_a_request_that_never_comes_fails_the_wait(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Waiting"))
        yield
        try:
            yield from t.next_request(mi.ScriptedRequestKind.SAVE_FILE, ticks=2)
        except LookupError as error:
            seen.append(str(error))

    mitsuami_app(steps, scripted=True)
    assert seen == ["the app asked for no SAVE_FILE"]


def test_return_opens_a_focused_lists_row(
    mitsuami_app: Callable[..., None],
) -> None:
    # Return on a focused list opens the row selected, as a double-click
    # does: on Kirigami too, whatever Qt's platform theme.
    opened: list[str] = []

    def steps() -> Iterator[None]:
        view = mi.ListView(["Ada", "Grace"], build=mi.Text, height=120)
        view.activated.connect(opened.append)
        window = mi.Window("Test", mi.Column(view), size=(200, 160))
        yield from t.until(lambda: t.by_role(window, mi.A11yRole.LIST_ITEM, "Grace"))
        t.focus_as_user(view)
        t.select_row(t.one(t.by_role(window, mi.A11yRole.LIST_ITEM, "Grace")))
        yield
        t.press_key(view, mi.Shortcut(mi.Key.ENTER))
        yield from t.until(lambda: opened)

    mitsuami_app(steps)
    assert opened == ["Grace"]


@pytest.mark.skipif(
    mi.toolkit() in {mi.Toolkit.APPKIT, mi.Toolkit.WINUI, mi.Toolkit.WIN32},
    reason="the sidebar takes no Return there, as Finder's: a double-click activates",
)
def test_return_activates_a_sidebars_chosen_item(
    mitsuami_app: Callable[..., None],
) -> None:
    activated: list[int] = []

    def steps() -> Iterator[None]:
        sidebar = mi.Sidebar(
            sections=[
                mi.SidebarSection(
                    "Places", [mi.SidebarItem("Home"), mi.SidebarItem("Trash")]
                )
            ],
        )
        sidebar.item_activated.connect(activated.append)
        # Wide enough for the sidebar to show: Kirigami folds it away in a
        # narrow window, where no key reaches it.
        window = mi.Window("Test", mi.Column(mi.Text("Content")), size=(700, 400))
        window.add(sidebar)
        yield
        sidebar.selected = 1
        t.focus_as_user(sidebar)
        yield
        t.press_key(sidebar, mi.Shortcut(mi.Key.ENTER))
        yield from t.until(lambda: activated)

    mitsuami_app(steps)
    assert activated == [1]


def test_a_key_at_a_sidebar_folded_away_is_refused_as_not_shown(
    mitsuami_app: Callable[..., None],
) -> None:
    # A window too narrow for its sidebar: Kirigami and WinUI fold it away, and a
    # key there is refused as at a node not shown (CALL_ORDER_INVALID), not
    # as one that takes no keys. GTK's collapsed split view still shows it.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        sidebar = mi.Sidebar(
            sections=[mi.SidebarSection("Places", [mi.SidebarItem("Home")])]
        )
        window = mi.Window("Test", mi.Column(mi.Text("Content")), size=(300, 200))
        window.add(sidebar)
        yield
        try:
            t.press_key(sidebar, mi.Shortcut(mi.Key.ENTER))
            seen.append("taken")
        except mi.MitsuamiError as error:
            seen.append(error.result)

    mitsuami_app(steps)
    # AppKit's sidebar takes no Return, folded or not: Finder's doesn't.
    expected = {
        mi.Toolkit.QT: mi.Result.ERROR_CALL_ORDER_INVALID,
        mi.Toolkit.WINUI: mi.Result.ERROR_CALL_ORDER_INVALID,
        mi.Toolkit.APPKIT: mi.Result.ERROR_FEATURE_UNSUPPORTED,
    }
    assert seen == [expected.get(mi.toolkit(), "taken")]


def test_acting_on_a_node_the_core_hides_is_refused_as_not_shown(
    mitsuami_app: Callable[..., None],
) -> None:
    # A node hidden by its style, or on a tab's page not chosen, isn't
    # shown: an action there is refused as not shown (CALL_ORDER_INVALID)
    # on every toolkit, before the platform is asked. The chosen page's
    # are acted on.
    clicked: list[str] = []
    seen: list[object] = []

    def button(name: str) -> mi.Button:
        made = mi.Button(name)
        made.clicked.connect(lambda: clicked.append(name))
        return made

    def steps() -> Iterator[None]:
        hidden = button("Hidden")
        hidden.hidden = True
        shown = button("Shown")
        later = button("Later")
        tabs = mi.Tabs(
            mi.Column(shown), mi.Column(later), tab_titles=["One", "Two"], selected=0
        )
        mi.Window("Test", mi.Column(hidden, tabs), size=(400, 300))
        yield
        for node in (hidden, later, shown):
            try:
                t.activate(node)
                seen.append("acted")
            except mi.MitsuamiError as error:
                seen.append(error.result)
        yield

    mitsuami_app(steps)
    refused = mi.Result.ERROR_CALL_ORDER_INVALID
    assert seen == [refused, refused, "acted"]
    assert clicked == ["Shown"]
