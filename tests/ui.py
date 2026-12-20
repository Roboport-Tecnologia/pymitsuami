"""Driving an app in a test through MIMI_ROP_testing: the start of what
becomes the pytest plugin (docs/ARCHITECTURE.md §8, step 6)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import Any

import mitsuami as mi
from mitsuami import raw
from mitsuami._errors import check
from mitsuami.raw import ffi

TESTING = raw.MIMI_ROP_TESTING_EXTENSION_NAME

type CData = Any


def query(window: mi.Window, kind: int, text: str) -> list[CData]:
    """The handles of the nodes in `window` that a query finds."""
    text_c = ffi.new("char[]", text.encode())
    q = ffi.new(
        "MimiNodeQueryROP *",
        {"type": raw.MIMI_TYPE_NODE_QUERY_ROP, "kind": kind, "text": text_c},
    )
    count = ffi.new("uint32_t *")
    _check(raw.mimiQueryNodesROP(window.handle, q, 0, count, ffi.NULL))
    nodes = ffi.new("MimiNode[]", count[0])
    _check(raw.mimiQueryNodesROP(window.handle, q, count[0], count, nodes))
    return [nodes[i] for i in range(count[0])]


def by_text(window: mi.Window, text: str) -> CData:
    found = query(window, raw.MIMI_NODE_QUERY_KIND_TEXT_ROP, text)
    assert len(found) == 1, f"{len(found)} nodes show {text!r}"
    return found[0]


def by_role(window: mi.Window, role: int, name: str) -> CData:
    """The node of an accessible role with this name: a list's row is a
    LIST_ITEM, a tree's a TREE_ITEM, named by what it shows."""
    found = all_by_role(window, role, name)
    assert len(found) == 1, f"{len(found)} nodes are {name!r}"
    return found[0]


def all_by_role(window: mi.Window, role: int, name: str) -> list[CData]:
    """The nodes of an accessible role with this name: none while the
    platform hasn't built them yet (a list's rows, as it lays them out)."""
    name_c = ffi.new("char[]", name.encode())
    q = ffi.new(
        "MimiNodeQueryROP *",
        {
            "type": raw.MIMI_TYPE_NODE_QUERY_ROP,
            "kind": raw.MIMI_NODE_QUERY_KIND_ROLE_ROP,
            "role": role,
            "text": name_c,
        },
    )
    count = ffi.new("uint32_t *")
    _check(raw.mimiQueryNodesROP(window.handle, q, 0, count, ffi.NULL))
    nodes = ffi.new("MimiNode[]", count[0])
    _check(raw.mimiQueryNodesROP(window.handle, q, count[0], count, nodes))
    return [nodes[i] for i in range(count[0])]


def click(node: CData) -> None:
    _check(
        raw.mimiPerformA11yActionROP(
            node, raw.MIMI_A11Y_ACTION_ACTIVATE_ROP, 0, ffi.NULL
        )
    )


def act(node: CData, action: int, index: int = 0) -> None:
    """An action as assistive technology performs it (MimiA11yActionROP),
    with its index where it takes one."""
    _check(raw.mimiPerformA11yActionROP(node, action, index, ffi.NULL))


def type_text(node: CData, text: str) -> None:
    _check(raw.mimiTypeTextROP(node, text.encode()))


def focus(node: CData) -> None:
    _check(
        raw.mimiPerformA11yActionROP(node, raw.MIMI_A11Y_ACTION_FOCUS_ROP, 0, ffi.NULL)
    )


def name(node: CData) -> str:
    """What assistive technology reads as its name."""
    count = ffi.new("uint32_t *")
    which = raw.MIMI_A11Y_TEXT_NAME_ROP
    _check(raw.mimiGetA11yTextROP(node, which, 0, count, ffi.NULL))
    text = ffi.new("char[]", count[0])
    _check(raw.mimiGetA11yTextROP(node, which, count[0], count, text))
    return raw.utf8(text)


def press_key(node: CData, shortcut: mi.Shortcut) -> None:
    key = ffi.new("MimiShortcut *", shortcut._c())
    _check(raw.mimiPressKeyROP(node, key))


def drag_files(node: CData, phase: int, paths: list[str]) -> None:
    keep = [ffi.new("char[]", p.encode()) for p in paths]
    array = ffi.new("const char *[]", keep)
    _check(raw.mimiDragFilesROP(node, phase, len(keep), array))


def _check(result: int) -> None:
    # The package's check: it raises with the library's message.
    check(result, "a MIMI_ROP_testing call")


def until(done: Callable[[], object], ticks: int = 100) -> Iterator[None]:
    """Steps until `done()` is true, for up to `ticks` ticks: what the
    platform builds as it lays out (a list's rows) may take more than one.
    `yield from ui.until(...)` in a test's steps."""
    for _ in range(ticks):
        if done():
            return
        yield


def run_steps(
    steps: Callable[[], Iterator[None]],
    extensions: Sequence[str] = (),
    *,
    scripted: bool = False,
) -> None:
    """Runs an app through `steps`, a generator: it runs to its first yield
    once the app is ready (make the window there), then on to the next at
    each tick of a timer, so the platform shows what one step did before
    the next looks. The app ends after the last. MIMI_ROP_testing is
    enabled, and `extensions` with it. `scripted`: the platform's services
    are testing's, which the test answers (`take_request`)."""

    def ready() -> None:
        it = steps()
        next(it)

        def tick() -> None:
            if next(it, StopIteration) is StopIteration:
                mi.exit()

        mi.every(0.05, tick)

    def script(instance: CData) -> None:
        _check(raw.mimiUseScriptedServicesROP(instance))

    hooks = mi._app._created
    if scripted:
        hooks.append(script)
    try:
        mi.run("com.example.Test", "Test", ready, extensions=[TESTING, *extensions])
    finally:
        if scripted:
            hooks.remove(script)


def take_request(kind: int, found: list[int]) -> Iterator[None]:
    """Steps until a scripted request of `kind` waits, and takes it into
    `found`: `yield from ui.take_request(...)`, then answer it."""
    request = ffi.new("MimiScriptedRequestROP *")

    def taken() -> bool:
        _check(raw.mimiTakeScriptedRequestROP(mi._core.APP.instance, kind, request))
        return int(request[0]) != 0

    yield from until(taken)
    if request[0] == 0:
        raise AssertionError("no scripted request of that kind came")
    found.append(int(request[0]))


def c_text(c: CData) -> str:
    """A C string the library gave: empty for NULL."""
    return mi._core.read_utf8(c)


def request_info(request: int) -> CData:
    """What a request the test took asks."""
    info = ffi.new(
        "MimiScriptedRequestInfoROP *",
        {"type": raw.MIMI_TYPE_SCRIPTED_REQUEST_INFO_ROP},
    )
    _check(raw.mimiGetScriptedRequestInfoROP(mi._core.APP.instance, request, info))
    return info
