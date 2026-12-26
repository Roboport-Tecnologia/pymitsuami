"""Drives an app as its user does, for its tests: finds nodes as a screen
reader's search does (by role, text, label or test id), and acts on them
through the platform's own accessibility and input, so the app hears what
the user's doing it would send, during the call. As mitsuamia's
`Mitsuamia.Testing`.

The app enables MIMI_ROP_testing (`run(extensions=[mi.testing.EXTENSION])`),
which a test build of libmitsuami has. With `run(created=lambda _:
use_scripted_services())`, the platform's services are testing's: what
the app asks of them (an alert, a file dialog, the trash, a launch) waits
for the test's answer (`take_request`), and the clipboard, notifications,
the menu bar and the tray are faked.

Every call is the app's thread's, as the app's own are.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Generator, Hashable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mitsuami import raw
from mitsuami.raw import ffi, lib

from ._core import APP, NodeCore, path_bytes, read_path, read_utf8, utf8, verify_access
from ._enums import (
    A11yAction,
    A11yRole,
    A11yStateFlags,
    A11yText,
    AlertStyle,
    FileDrag,
    MenuTarget,
    NodeQueryKind,
    RequestOutcome,
    RowDrop,
    ScriptedMenuItemFlags,
    ScriptedRequestFlags,
    ScriptedRequestKind,
    ScriptedTrayFlags,
)
from ._errors import check
from ._features import sidebar_item_id
from ._menus import Shortcut, global_item_id, node_item_id
from ._requests import FileFilter
from ._values import Point, Rect

type CData = Any

EXTENSION: str = raw.MIMI_ROP_TESTING_EXTENSION_NAME
"""The testing extension's name, for `run(extensions=...)`."""


def _check(result: int, function: str) -> None:
    if result == lib.MIMI_ERROR_FUNCTION_UNSUPPORTED:
        raise RuntimeError(
            f"{function} is {EXTENSION}'s: enable it in run(extensions=...)"
        )
    check(result, function)


def _text(value: str | None) -> CData:
    return ffi.NULL if value is None else ffi.new("char[]", utf8(value))


def _two_call[T](fill: Callable[[int, CData], int], new: Callable[[int], T]) -> T:
    """The two-call idiom: the count asked, then the items, again if they
    grew between."""
    count: CData = ffi.new("uint32_t *")
    while True:
        fill(0, count)
        items = new(count[0])
        if fill(count[0], count) != lib.MIMI_ERROR_SIZE_INSUFFICIENT:
            return items


# ── Running an app through steps ────────────────────────────────────────────


def run_steps(
    steps: Callable[[], Iterator[None]],
    extensions: Sequence[str] = (),
    *,
    scripted: bool = False,
    interval: float = 0.05,
) -> None:
    """Runs an app through `steps`, a generator: it runs to its first yield
    once the app is ready (make the windows there), then on to the next at
    each tick, `interval` seconds apart, so the platform shows what one
    step did before the next looks. The app ends after the last, and an
    exception in a step ends it and is raised here. MIMI_ROP_testing is
    enabled, and `extensions` with it; `scripted`, the platform's services
    are testing's (`use_scripted_services`)."""
    from ._app import every, exit, run

    def ready() -> None:
        it = steps()
        next(it)

        def tick() -> None:
            if next(it, StopIteration) is StopIteration:
                exit()

        every(interval, tick)

    def created(_: object) -> None:
        use_scripted_services()

    run(
        "com.example.Test",
        "Test",
        ready,
        extensions=[EXTENSION, *extensions],
        created=created if scripted else None,
    )


def until(done: Callable[[], object], ticks: int = 100) -> Iterator[None]:
    """Steps until `done()` is true, for up to `ticks` ticks: what the
    platform builds as it lays out (a list's rows) may take more than one.
    `yield from until(...)` in a test's steps; it doesn't fail by itself,
    so the test's assertion says what didn't come."""
    for _ in range(ticks):
        if done():
            return
        yield


def next_request(
    kind: ScriptedRequestKind, ticks: int = 100
) -> Generator[None, None, ScriptedRequest]:
    """Takes the next request of a kind, stepping until the app makes it:
    `request = yield from next_request(ScriptedRequestKind.ALERT)`.
    LookupError if none comes in `ticks`."""
    for _ in range(ticks):
        request = take_request(kind)
        if request is not None:
            return request
        yield
    raise LookupError(f"the app asked for no {kind.name}")


# ── Finding ─────────────────────────────────────────────────────────────────


def _query(
    window: NodeCore, kind: NodeQueryKind, role: A11yRole, text: str | None
) -> list[NodeCore]:
    verify_access()
    text_c = _text(text)
    query: CData = ffi.new(
        "MimiNodeQueryROP *",
        {
            "type": lib.MIMI_TYPE_NODE_QUERY_ROP,
            "kind": int(kind),
            "role": int(role),
            "text": text_c,
        },
    )
    count: CData = ffi.new("uint32_t *")
    while True:
        _check(
            lib.mimiQueryNodesROP(window.handle, query, 0, count, ffi.NULL),
            "mimiQueryNodesROP",
        )
        nodes: CData = ffi.new("MimiNode[]", count[0])
        result = lib.mimiQueryNodesROP(window.handle, query, count[0], count, nodes)
        if result == lib.MIMI_ERROR_SIZE_INSUFFICIENT:
            continue
        _check(result, "mimiQueryNodesROP")
        return [NodeCore.adopt(nodes[i]) for i in range(count[0])]


def by_role(
    window: NodeCore, role: A11yRole, name: str | None = None
) -> list[NodeCore]:
    """The nodes with a role, in reading order; with a name, only those
    named so: `by_role(window, A11yRole.BUTTON, "Save")`, a list's row by
    its text (`A11yRole.LIST_ITEM`)."""
    return _query(window, NodeQueryKind.ROLE, role, name)


def by_text(window: NodeCore, text: str) -> list[NodeCore]:
    """The nodes that show a text: a text, a heading, a control's caption."""
    return _query(window, NodeQueryKind.TEXT, A11yRole(0), text)


def by_label(window: NodeCore, label: str) -> list[NodeCore]:
    """The nodes assistive technology names so, but texts: form fields."""
    return _query(window, NodeQueryKind.LABEL, A11yRole(0), label)


def by_test_id(window: NodeCore, test_id: str) -> list[NodeCore]:
    """The nodes with a test id (`node.test_id`): the last resort."""
    return _query(window, NodeQueryKind.TEST_ID, A11yRole(0), test_id)


def one[N: NodeCore](found: Sequence[N]) -> N:
    """The one node a query finds: none or several is the test's failure."""
    if len(found) != 1:
        raise LookupError(
            "no node found" if not found else f"{len(found)} nodes found, not one"
        )
    return found[0]


# ── Reading ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AccessibleState:
    """What assistive technology reads of a node, its text aside: its role,
    what it is now (shown, enabled, checked…), its level in a tree, and
    where it is in its window, in points."""

    role: A11yRole
    flags: A11yStateFlags
    level: int
    frame: Rect

    @property
    def shown(self) -> bool:
        return A11yStateFlags.SHOWN in self.flags

    @property
    def enabled(self) -> bool:
        return A11yStateFlags.ENABLED in self.flags

    @property
    def focused(self) -> bool:
        return A11yStateFlags.FOCUSED in self.flags

    @property
    def checked(self) -> bool:
        return A11yStateFlags.CHECKED in self.flags

    @property
    def selected(self) -> bool:
        return A11yStateFlags.SELECTED in self.flags

    @property
    def expanded(self) -> bool:
        return A11yStateFlags.EXPANDED in self.flags


def accessible_state(node: NodeCore) -> AccessibleState:
    """What assistive technology reads of it, its text aside."""
    verify_access()
    state: CData = ffi.new("MimiA11yStateROP *", {"type": lib.MIMI_TYPE_A11Y_STATE_ROP})
    _check(lib.mimiGetA11yStateROP(node.handle, state), "mimiGetA11yStateROP")
    return AccessibleState(
        A11yRole(state.role),
        A11yStateFlags(state.flags),
        int(state.level),
        Rect._from_c(state.frame),
    )


def _read_text(node: NodeCore, which: A11yText) -> str:
    verify_access()
    count: CData = ffi.new("uint32_t *")
    while True:
        _check(
            lib.mimiGetA11yTextROP(node.handle, int(which), 0, count, ffi.NULL),
            "mimiGetA11yTextROP",
        )
        if count[0] == 0:
            return ""
        text: CData = ffi.new("char[]", count[0])
        result = lib.mimiGetA11yTextROP(node.handle, int(which), count[0], count, text)
        if result == lib.MIMI_ERROR_SIZE_INSUFFICIENT:
            continue
        _check(result, "mimiGetA11yTextROP")
        return read_utf8(text)


def accessible_name(node: NodeCore) -> str:
    """Its name as assistive technology reads it: empty when it has none,
    or isn't shown."""
    return _read_text(node, A11yText.NAME)


def accessible_value(node: NodeCore) -> str:
    """Its value as assistive technology reads it ("3 of 5", a field's
    text)."""
    return _read_text(node, A11yText.VALUE)


# ── Acting, as the user does ────────────────────────────────────────────────


def _act(
    node: NodeCore, action: A11yAction, index: int = 0, value: str | None = None
) -> None:
    verify_access()
    _check(
        lib.mimiPerformA11yActionROP(node.handle, int(action), index, _text(value)),
        "mimiPerformA11yActionROP",
    )


def activate(node: NodeCore) -> None:
    """Presses, clicks or toggles it: the control's own action."""
    _act(node, A11yAction.ACTIVATE)


def focus_as_user(node: NodeCore) -> None:
    """Gives it the focus, as the user's Tab or click does."""
    _act(node, A11yAction.FOCUS)


def enter(node: NodeCore, value: str) -> None:
    """Enters a value as the user does: a field's whole text, an option or
    a tab by its text, a slider's or number's value, a colour as
    `#rrggbb`."""
    _act(node, A11yAction.SET_VALUE, value=value)


def step_up(node: NodeCore) -> None:
    """Steps a slider or number input up a step."""
    _act(node, A11yAction.INCREMENT)


def step_down(node: NodeCore) -> None:
    """Steps a slider or number input down a step."""
    _act(node, A11yAction.DECREMENT)


def expand_row(row: NodeCore) -> None:
    """Opens a tree's row."""
    _act(row, A11yAction.EXPAND)


def collapse_row(row: NodeCore) -> None:
    """Closes a tree's row."""
    _act(row, A11yAction.COLLAPSE)


def select_row(row: NodeCore) -> None:
    """Selects a list's, table's or tree's row: the selection is it alone."""
    _act(row, A11yAction.SELECT)


def add_row_to_selection(row: NodeCore) -> None:
    """Adds a row to the selection, keeping the rows selected, as a Ctrl or
    Cmd click does: only where several can be selected."""
    _act(row, A11yAction.ADD_TO_SELECTION)


def press_header(table: NodeCore, column: int) -> None:
    """Presses the header of a table's column."""
    _act(table, A11yAction.PRESS_HEADER, column)


def close_tab(tabs: NodeCore, index: int) -> None:
    """Closes one of its document tabs, as its close button does."""
    _act(tabs, A11yAction.CLOSE_TAB, index)


def choose_suggestion(search: NodeCore, index: int) -> None:
    """Chooses one of a search field's suggestions."""
    _act(search, A11yAction.CHOOSE_SUGGESTION, index)


def _menu_id(found: int | None, node: object, title: str) -> int:
    if found is None:
        raise LookupError(f"{node} has no menu item {title!r}")
    return found


def choose_menu_item(button: NodeCore, title: str) -> None:
    """Chooses an item of a menu button's or split button's menu, by its
    title, without the menu opening. A menu built as it opens is built
    once to find the title, then again as the choice opens it."""
    found = node_item_id(button, MenuTarget.BUTTON_MENU, title)
    _act(button, A11yAction.MENU_ITEM, _menu_id(found, button, title))


def choose_context_menu_item(node: NodeCore, title: str) -> None:
    """Chooses an item of its context menu, by its title, without the menu
    opening."""
    found = node_item_id(node, MenuTarget.CONTEXT_MENU, title)
    _act(node, A11yAction.CONTEXT_MENU_ITEM, _menu_id(found, node, title))


def choose_item_menu_item(sidebar: NodeCore, item: str, title: str) -> None:
    """Chooses an item of one of a sidebar's items' menus, by the sidebar
    item's title and its own."""
    found = sidebar_item_id(sidebar, item, title)
    _act(sidebar, A11yAction.SIDEBAR_ITEM_MENU_ITEM, _menu_id(found, sidebar, title))


def press_key(node: NodeCore, key: Shortcut) -> None:
    """Presses a key, with its modifiers, as the keyboard does: shortcuts
    first, then the focused control."""
    verify_access()
    native: CData = ffi.new("MimiShortcut *", key._c())
    _check(lib.mimiPressKeyROP(node.handle, native), "mimiPressKeyROP")


def type_text(node: NodeCore, text: str) -> None:
    """Types a text a key at a time, where the caret is."""
    verify_access()
    _check(lib.mimiTypeTextROP(node.handle, _text(text)), "mimiTypeTextROP")


def scroll_by(node: NodeCore, dx: float, dy: float) -> None:
    """Scrolls as the wheel or trackpad does, by points."""
    verify_access()
    _check(lib.mimiScrollByROP(node.handle, dx, dy), "mimiScrollByROP")


def hover(node: NodeCore, over: bool = True) -> None:
    """The pointer comes over a node that reports hover, or leaves it."""
    verify_access()
    _check(lib.mimiSetPointerOverROP(node.handle, over), "mimiSetPointerOverROP")


def click_at(drawn: NodeCore, point: Point | tuple[float, float]) -> None:
    """Clicks a drawn view at a point, in its own coordinates."""
    verify_access()
    at = Point.of(point)
    _check(lib.mimiClickAtROP(drawn.handle, at.x, at.y), "mimiClickAtROP")


def click(node: NodeCore) -> None:
    """Clicks a container or group that hears clicks (`clicked`), as the
    mouse does. A control is pressed with `activate`, and a drawn view
    clicked with `click_at`."""
    verify_access()
    _check(lib.mimiClickROP(node.handle), "mimiClickROP")


def double_click(node: NodeCore) -> None:
    """Double-clicks a node that reports double clicks."""
    verify_access()
    _check(lib.mimiDoubleClickROP(node.handle), "mimiDoubleClickROP")


def _paths(paths: Sequence[str | os.PathLike[str]]) -> tuple[int, CData, list[object]]:
    keep: list[object] = [ffi.new("char[]", path_bytes(p)) for p in paths]
    array: CData = ffi.new("const char *[]", keep) if keep else ffi.NULL
    keep.append(array)
    return len(paths), array, keep


def drop_files(node: NodeCore, paths: Sequence[str | os.PathLike[str]]) -> None:
    """Drops files from the file manager on a node that takes them: they
    come over it, then drop."""
    verify_access()
    count, array, _keep = _paths(paths)
    for phase in (FileDrag.ENTER, FileDrag.DROP):
        _check(
            lib.mimiDragFilesROP(node.handle, int(phase), count, array),
            "mimiDragFilesROP",
        )


def move_rows(
    view: NodeCore, items: Sequence[Hashable], drop: RowDrop, target: object = None
) -> None:
    """Drags a list's or tree's items and drops them onto an item, before
    one, or at the end (where `target` isn't read), through the view's own
    drop handling: it hears `rows_moved` where the platform takes the
    drop."""
    verify_access()
    keys = getattr(view, "_keys", None)
    if keys is None:
        raise TypeError(f"{view} has no rows")

    def key_of(item: object) -> int:
        found = keys.find(item)
        if found is None:
            raise LookupError(f"{item!r} isn't in {view}")
        return int(found)

    rows = [key_of(item) for item in items]
    if drop == RowDrop.AT_END:
        onto = 0
    elif target is None:
        raise ValueError(f"{drop.name} needs a target row")
    else:
        onto = key_of(target)
    array: CData = ffi.new("MimiRowKey[]", rows)
    _check(
        lib.mimiMoveRowsROP(view.handle, len(rows), array, int(drop), onto),
        "mimiMoveRowsROP",
    )


def request_close(window: NodeCore) -> None:
    """Asks a window to close, as its close button does: it hears
    `close_requested`, and decides."""
    verify_access()
    _check(lib.mimiRequestWindowCloseROP(window.handle), "mimiRequestWindowCloseROP")


# ── The app's windows ───────────────────────────────────────────────────────


def windows() -> list[NodeCore]:
    """Every open window, oldest first: the app's, and those it opened and
    keeps to itself (a dialog, an About window)."""
    instance = verify_access()
    count: CData = ffi.new("uint32_t *")
    while True:
        _check(
            lib.mimiEnumerateWindowsROP(instance, 0, count, ffi.NULL),
            "mimiEnumerateWindowsROP",
        )
        found: CData = ffi.new("MimiNode[]", count[0])
        result = lib.mimiEnumerateWindowsROP(instance, count[0], count, found)
        if result == lib.MIMI_ERROR_SIZE_INSUFFICIENT:
            continue
        _check(result, "mimiEnumerateWindowsROP")
        return [NodeCore.adopt(found[i]) for i in range(count[0])]


def windows_titled(title: str) -> list[NodeCore]:
    """The open windows with a title, as assistive technology reads it,
    oldest first."""
    return [w for w in windows() if accessible_name(w) == title]


# ── The scripted services ───────────────────────────────────────────────────


def use_scripted_services() -> None:
    """Gives the app the scripted platform services, in `run(created=...)`:
    no real dialog, clipboard, notification, trash, launch, app menu or
    tray. What the app asks of them waits for the test's answer
    (`take_request`)."""
    _check(
        lib.mimiUseScriptedServicesROP(verify_access()), "mimiUseScriptedServicesROP"
    )


def waiting_requests() -> int:
    """How many requests wait to be taken, of any kind."""
    count: CData = ffi.new("uint32_t *")
    _check(
        lib.mimiGetScriptedRequestCountROP(verify_access(), count),
        "mimiGetScriptedRequestCountROP",
    )
    return int(count[0])


def _strings(array: CData, count: int) -> tuple[str, ...]:
    return tuple(read_utf8(array[i]) for i in range(count))


def _optional(c: CData) -> str | None:
    return None if c == ffi.NULL else read_utf8(c)


@dataclass(eq=False)
class ScriptedRequest:
    """What the app asked of the scripted services, which the test took
    (`take_request`): read as the app asked it, then answered once, as the
    user or the platform would."""

    _id: int
    kind: ScriptedRequestKind
    flags: ScriptedRequestFlags
    window: NodeCore | None
    """The window it shows on; None: none named."""
    title: str | None
    """An alert's or a dialog's title."""
    message: str | None
    """An alert's message."""
    style: AlertStyle
    buttons: tuple[str, ...]
    """An alert's buttons, as it shows them, the default first."""
    destructive_button: int
    """An alert's destructive button's index; -1: none."""
    filters: tuple[FileFilter, ...]
    """A dialog's filters."""
    default_name: str | None
    """A save dialog's suggested name."""
    start_folder: Path | None
    """The folder a dialog opens in; None: the platform's choice."""
    paths: tuple[Path, ...]
    """A trash's items, or the one path a launch opens."""
    url: str | None
    """The URL a launch opens; None: it opens a path."""
    _answered: bool = field(default=False, repr=False)

    def choose(self, button: int | str) -> None:
        """Answers an alert with a button, by its index or its title, as
        the user clicks it."""
        if isinstance(button, str):
            if button not in self.buttons:
                raise LookupError(
                    f"the alert has no button {button!r}: {', '.join(self.buttons)}"
                )
            button = self.buttons.index(button)
        index = button
        self._answer(
            lambda: lib.mimiAnswerAlertROP(APP.instance, self._id, index),
            "mimiAnswerAlertROP",
        )

    def open(self, *paths: str | os.PathLike[str]) -> None:
        """Answers an open dialog with the items chosen; none: cancelled."""
        count, array, _keep = _paths(paths)
        self._answer(
            lambda: lib.mimiAnswerOpenFileROP(APP.instance, self._id, count, array),
            "mimiAnswerOpenFileROP",
        )

    def save(self, path: str | os.PathLike[str] | None) -> None:
        """Answers a save dialog with the path chosen; None: cancelled."""
        path_c = ffi.NULL if path is None else ffi.new("char[]", path_bytes(path))
        self._answer(
            lambda: lib.mimiAnswerSaveFileROP(APP.instance, self._id, path_c),
            "mimiAnswerSaveFileROP",
        )

    def answer(
        self,
        outcome: RequestOutcome = RequestOutcome.COMPLETED,
        message: str | None = None,
    ) -> None:
        """Answers a trash or a launch as the platform would: done, the
        user said no, unavailable, or failed with a message saying why.
        Nothing was moved or opened: the test does what it wants the
        platform to have done first."""
        message_c = _text(message)
        self._answer(
            lambda: lib.mimiAnswerScriptedRequestROP(
                APP.instance, self._id, int(outcome), message_c
            ),
            "mimiAnswerScriptedRequestROP",
        )

    def _answer(self, answer: Callable[[], int], function: str) -> None:
        verify_access()
        if self._answered:
            raise RuntimeError(f"the {self.kind.name} was answered already")
        check(answer(), function)
        self._answered = True


def take_request(kind: ScriptedRequestKind) -> ScriptedRequest | None:
    """Takes the oldest request of a kind still waiting, or None: it waits
    for the test's answer, and one never answered is cancelled as the app
    ends."""
    instance = verify_access()
    request: CData = ffi.new("MimiScriptedRequestROP *")
    _check(
        lib.mimiTakeScriptedRequestROP(instance, int(kind), request),
        "mimiTakeScriptedRequestROP",
    )
    if request[0] == 0:
        return None
    info: CData = ffi.new(
        "MimiScriptedRequestInfoROP *",
        {"type": lib.MIMI_TYPE_SCRIPTED_REQUEST_INFO_ROP},
    )
    _check(
        lib.mimiGetScriptedRequestInfoROP(instance, request[0], info),
        "mimiGetScriptedRequestInfoROP",
    )
    filters = tuple(
        FileFilter(
            read_utf8(info.filters[i].name),
            _strings(info.filters[i].extensions, info.filters[i].extensionCount),
        )
        for i in range(info.filterCount)
    )
    return ScriptedRequest(
        int(request[0]),
        ScriptedRequestKind(info.kind),
        ScriptedRequestFlags(info.flags),
        None if info.window == ffi.NULL else NodeCore.adopt(info.window),
        _optional(info.title),
        _optional(info.message),
        AlertStyle(info.style),
        _strings(info.buttons, info.buttonCount),
        int(info.destructiveButton),
        filters,
        _optional(info.defaultName),
        None if info.startFolder == ffi.NULL else read_path(info.startFolder),
        tuple(read_path(info.paths[i]) for i in range(info.pathCount)),
        _optional(info.url),
    )


def clipboard_text() -> str | None:
    """The scripted clipboard's text: None when it holds none."""
    instance = verify_access()
    has: CData = ffi.new("MimiBool32 *")
    count: CData = ffi.new("uint32_t *")
    while True:
        _check(
            lib.mimiGetScriptedClipboardTextROP(instance, has, 0, count, ffi.NULL),
            "mimiGetScriptedClipboardTextROP",
        )
        if not has[0]:
            return None
        text: CData = ffi.new("char[]", max(count[0], 1))
        result = lib.mimiGetScriptedClipboardTextROP(
            instance, has, len(text), count, text
        )
        if result == lib.MIMI_ERROR_SIZE_INSUFFICIENT:
            continue
        _check(result, "mimiGetScriptedClipboardTextROP")
        return read_utf8(text)


def set_clipboard_text(text: str | None) -> None:
    """Puts text on the scripted clipboard, as another app copying it;
    None empties it."""
    _check(
        lib.mimiSetScriptedClipboardTextROP(verify_access(), _text(text)),
        "mimiSetScriptedClipboardTextROP",
    )


@dataclass(frozen=True, slots=True)
class ScriptedNotification:
    """A notification showing: its id, the app's or the one it was given."""

    id: str
    title: str
    body: str | None


def notifications() -> list[ScriptedNotification]:
    """The notifications showing, oldest first."""
    instance = verify_access()
    count: CData = ffi.new("uint32_t *")
    while True:
        _check(
            lib.mimiEnumerateScriptedNotificationsROP(instance, 0, count, ffi.NULL),
            "mimiEnumerateScriptedNotificationsROP",
        )
        shown: CData = ffi.new(
            "MimiScriptedNotificationROP[]",
            [{"type": lib.MIMI_TYPE_SCRIPTED_NOTIFICATION_ROP}] * count[0],
        )
        result = lib.mimiEnumerateScriptedNotificationsROP(
            instance, count[0], count, shown
        )
        if result == lib.MIMI_ERROR_SIZE_INSUFFICIENT:
            continue
        _check(result, "mimiEnumerateScriptedNotificationsROP")
        return [
            ScriptedNotification(
                read_utf8(shown[i].id),
                read_utf8(shown[i].title),
                _optional(shown[i].body),
            )
            for i in range(count[0])
        ]


def click_notification(notification_id: str) -> None:
    """Clicks a notification showing, as the user does: the app hears it
    (`mi.notification_activated`)."""
    _check(
        lib.mimiClickScriptedNotificationROP(verify_access(), _text(notification_id)),
        "mimiClickScriptedNotificationROP",
    )


def set_notification_outcome(outcome: RequestOutcome) -> None:
    """What showing a notification answers from now on: shown, the user
    turned the app's off (`CANCELLED`), or nothing shows them
    (`UNAVAILABLE`)."""
    _check(
        lib.mimiSetScriptedNotificationOutcomeROP(verify_access(), int(outcome)),
        "mimiSetScriptedNotificationOutcomeROP",
    )


@dataclass(frozen=True, slots=True)
class ScriptedMenuItem:
    """A menu bar's or the tray menu's item, as the app set it."""

    title: str
    flags: ScriptedMenuItemFlags

    @property
    def enabled(self) -> bool:
        return ScriptedMenuItemFlags.ENABLED in self.flags

    @property
    def checkable(self) -> bool:
        return ScriptedMenuItemFlags.CHECKABLE in self.flags

    @property
    def checked(self) -> bool:
        return ScriptedMenuItemFlags.CHECKED in self.flags

    @property
    def radio(self) -> bool:
        return ScriptedMenuItemFlags.RADIO in self.flags


def _global_id(target: MenuTarget, title: str) -> int:
    found = global_item_id(target, title)
    if found is None:
        menu = "tray menu" if target == MenuTarget.TRAY else "menu bar"
        raise LookupError(f"no {menu} item {title!r}")
    return found


def _choose_global(target: MenuTarget, title: str) -> None:
    _check(
        lib.mimiChooseMenuItemROP(
            verify_access(), int(target), _global_id(target, title)
        ),
        "mimiChooseMenuItemROP",
    )


def _global_item(target: MenuTarget, title: str) -> ScriptedMenuItem:
    instance = verify_access()
    state: CData = ffi.new(
        "MimiScriptedMenuItemROP *", {"type": lib.MIMI_TYPE_SCRIPTED_MENU_ITEM_ROP}
    )
    _check(
        lib.mimiGetScriptedMenuItemROP(
            instance, int(target), _global_id(target, title), state
        ),
        "mimiGetScriptedMenuItemROP",
    )
    return ScriptedMenuItem(read_utf8(state.title), ScriptedMenuItemFlags(state.flags))


def choose_menu_bar_item(title: str) -> None:
    """Chooses the menu bar's item with a title, as a click does: the app's
    menu bar first, then the windows' own. Unlike a node's actions, the
    app hears it a turn later, as the platform's menus send it."""
    _choose_global(MenuTarget.MENU_BAR, title)


def choose_tray_item(title: str) -> None:
    """Chooses the tray menu's item with a title, as a click does: the app
    hears it a turn later."""
    _choose_global(MenuTarget.TRAY, title)


def menu_bar_item(title: str) -> ScriptedMenuItem:
    """The menu bar's item with a title, as the app set it."""
    return _global_item(MenuTarget.MENU_BAR, title)


def tray_item(title: str) -> ScriptedMenuItem:
    """The tray menu's item with a title, as the app set it."""
    return _global_item(MenuTarget.TRAY, title)


@dataclass(frozen=True, slots=True)
class ScriptedTray:
    """The tray icon the app shows: its title and tooltip, with one."""

    shown: bool
    title: str | None
    tooltip: str | None


def tray() -> ScriptedTray:
    """The tray icon the app shows, as the scripted services hold it."""
    state: CData = ffi.new(
        "MimiScriptedTrayROP *", {"type": lib.MIMI_TYPE_SCRIPTED_TRAY_ROP}
    )
    _check(lib.mimiGetScriptedTrayROP(verify_access(), state), "mimiGetScriptedTrayROP")
    shown = ScriptedTrayFlags.SHOWN in ScriptedTrayFlags(state.flags)
    tooltip = _optional(state.tooltip) if shown else None
    return ScriptedTray(
        shown, read_utf8(state.title) if shown else None, tooltip or None
    )


def set_tray_host(running: bool) -> None:
    """The tray's host goes away (as a Linux panel quitting) or comes
    back: the app hears whether its icon shows."""
    _check(
        lib.mimiSetScriptedTrayHostROP(verify_access(), running),
        "mimiSetScriptedTrayHostROP",
    )


__all__ = [
    "EXTENSION",
    "AccessibleState",
    "ScriptedMenuItem",
    "ScriptedNotification",
    "ScriptedRequest",
    "ScriptedTray",
    "accessible_name",
    "accessible_state",
    "accessible_value",
    "activate",
    "add_row_to_selection",
    "by_label",
    "by_role",
    "by_test_id",
    "by_text",
    "choose_context_menu_item",
    "choose_item_menu_item",
    "choose_menu_bar_item",
    "choose_menu_item",
    "choose_suggestion",
    "choose_tray_item",
    "click",
    "click_at",
    "click_notification",
    "clipboard_text",
    "close_tab",
    "collapse_row",
    "double_click",
    "drop_files",
    "enter",
    "expand_row",
    "focus_as_user",
    "hover",
    "menu_bar_item",
    "move_rows",
    "next_request",
    "notifications",
    "one",
    "press_header",
    "press_key",
    "request_close",
    "run_steps",
    "scroll_by",
    "select_row",
    "set_clipboard_text",
    "set_notification_outcome",
    "set_tray_host",
    "step_down",
    "step_up",
    "take_request",
    "tray",
    "tray_item",
    "type_text",
    "until",
    "use_scripted_services",
    "waiting_requests",
    "windows",
    "windows_titled",
]
