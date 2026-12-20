"""Events a call turns on: keys, file drops, menus."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import mitsuami as mi
from mitsuami import raw
from mitsuami import testing as t
from mitsuami._core import NodeCore
from mitsuami._errors import check

SAVE = mi.Shortcut("s", mi.ShortcutModifierFlags.PRIMARY)


def test_a_container_takes_its_keys(mitsuami_app: Callable[..., None]) -> None:
    pressed: list[mi.Shortcut] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(a11y_label="Name")
        column = mi.Column(field, keys=[SAVE], on_key_pressed=pressed.append)
        window = mi.Window("Test", column, size=(200, 100))
        yield
        node = t.one(t.by_label(window, "Name"))
        t.focus_as_user(node)
        yield
        t.press_key(column, SAVE)
        yield

    mitsuami_app(steps)
    assert pressed == [SAVE]


def test_a_container_takes_dropped_files(
    mitsuami_app: Callable[..., None], tmp_path: Path
) -> None:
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
        node = t.one(t.by_label(window, "Drop zone"))
        t.drop_files(node, [dropped])
        yield

    mitsuami_app(steps)
    assert ("dropped", (dropped,)) in seen
    assert ("over", True) in seen


def test_a_menu_bar_shortcut_chooses_its_item(
    mitsuami_app: Callable[..., None],
) -> None:
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        # GTK takes synthesized keys with modifiers at a focused control that
        # isn't a text field: a text input and the window refuse them.
        button = mi.Button("Focus me")
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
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
        node = t.one(t.by_text(window, "Focus me"))
        t.focus_as_user(node)
        yield
        t.press_key(node, SAVE)
        yield

    mitsuami_app(steps)
    assert chosen == ["save"]


def test_choosing_a_context_menus_item_runs_its_action(
    mitsuami_app: Callable[..., None],
) -> None:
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
        node = t.one(t.by_text(window, "Right-click me"))
        _act_by_id(node, raw.MIMI_A11Y_ACTION_CONTEXT_MENU_ITEM_ROP, 2)
        yield

    mitsuami_app(steps)
    assert chosen == ["share"]


def test_choosing_from_menus_built_as_they_open(
    mitsuami_app: Callable[..., None],
) -> None:
    chosen: list[str] = []
    built: list[str] = []

    def button_menu() -> list[mi.MenuEntry]:
        built.append("button")
        return [mi.MenuItem("Start feature", lambda: chosen.append("feature"))]

    def context_menu() -> list[mi.MenuEntry]:
        built.append("context")
        return [mi.MenuItem("Copy", lambda: chosen.append("copy"))]

    def steps() -> Iterator[None]:
        flow = mi.MenuButton("Git-Flow")
        flow.build_menu(button_menu, mi.MenuTarget.BUTTON_MENU)
        text = mi.Text("Right-click me")
        text.build_menu(context_menu)
        window = mi.Window("Test", mi.Column(flow, text), size=(200, 100))
        yield
        # Each action opens the menu first, as a user does: the menu is
        # built then, and the item chosen from it.
        _act_by_id(flow, raw.MIMI_A11Y_ACTION_MENU_ITEM_ROP, 1)
        _act_by_id(
            t.one(t.by_text(window, "Right-click me")),
            raw.MIMI_A11Y_ACTION_CONTEXT_MENU_ITEM_ROP,
            1,
        )
        yield

    mitsuami_app(steps)
    assert built == ["button", "context"]
    assert chosen == ["feature", "copy"]


def test_a_menu_follows_the_state_its_items_read(
    mitsuami_app: Callable[..., None],
) -> None:
    chosen: list[str] = []
    items: list[int] = []
    running = False
    titles: list[object] = []

    def toggle() -> None:
        nonlocal running
        running = not running
        chosen.append("stop" if not running else "start")

    def steps() -> Iterator[None]:
        machine = mi.MenuButton(
            "Machine",
            menu=[
                mi.MenuItem(lambda: "Stop" if running else "Start", toggle),
                # Only while it runs: until then the menu has one item.
                mi.MenuItem(
                    "Reset", lambda: chosen.append("reset"), visible=lambda: running
                ),
            ],
        )
        items.append(len(machine.menu))
        mi.Window("Test", mi.Column(machine), size=(200, 100))
        yield
        t.choose_menu_item(machine, "Start")
        yield
        # The click was an event: the menu was read again and sent, with
        # Stop for Start and Reset shown.
        followed = mi._menus._followed[
            (mi._core.key(machine.handle), int(mi.MenuTarget.BUTTON_MENU))
        ]
        titles.append(followed.sent)
        t.choose_menu_item(machine, "Reset")
        yield

    mitsuami_app(steps)
    assert items == [2]
    assert chosen == ["start", "reset"]
    sent = titles[0]
    assert isinstance(sent, tuple)
    assert [row[1] for row in sent[0]] == ["Stop", "Reset"]


def test_menus_are_read_again_only_after_the_apps_code_ran(
    mitsuami_app: Callable[..., None],
) -> None:
    # An event no handler heard changed nothing a menu reads: its menus
    # aren't read again. One a handler heard, they are.
    reads: list[int] = []
    seen: list[int] = []

    def title() -> str:
        reads.append(1)
        return "Live"

    def steps() -> Iterator[None]:
        machine = mi.MenuButton("Machine", menu=[mi.MenuItem(title)])
        mi.Window("Test", mi.Column(machine), size=(200, 100))
        yield
        heard: mi.Signal[[]] = mi.Signal()
        heard.connect(lambda: None)
        before = len(reads)
        mi._app._guarded(lambda: None, only_if_ran=True)
        seen.append(len(reads) - before)
        mi._app._guarded(heard.emit, only_if_ran=True)
        seen.append(len(reads) - before)

    mitsuami_app(steps)
    assert seen[0] == 0
    assert seen[1] > 0


def _act_by_id(node: NodeCore, action: int, item_id: int) -> None:
    """A menu's item chosen by its id, as the library numbers it: for the
    tests of those ids, which choosing by title would hide."""
    check(
        raw.mimiPerformA11yActionROP(node.handle, action, item_id, raw.ffi.NULL), "act"
    )
