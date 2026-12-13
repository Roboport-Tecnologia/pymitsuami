"""examples/raw_counter.py, run and clicked through MIMI_ROP_testing."""

from __future__ import annotations

import raw_counter

from mitsuami.raw import *
from mitsuami.raw import CData, ffi, utf8


def query_one(window: CData, kind: int, text: bytes) -> CData:
    text_c = ffi.new("char[]", text)
    query = ffi.new(
        "MimiNodeQueryROP *",
        {"type": MIMI_TYPE_NODE_QUERY_ROP, "kind": kind, "text": text_c},
    )
    count = ffi.new("uint32_t *")
    assert MIMI_SUCCEEDED(mimiQueryNodesROP(window, query, 0, count, ffi.NULL))
    assert count[0] == 1, f"{count[0]} nodes have {text!r}"
    nodes = ffi.new("MimiNode[]", count[0])
    assert MIMI_SUCCEEDED(mimiQueryNodesROP(window, query, count[0], count, nodes))
    node: CData = nodes[0]
    return node


def a11y_name(node: CData) -> str:
    count = ffi.new("uint32_t *")
    assert MIMI_SUCCEEDED(
        mimiGetA11yTextROP(node, MIMI_A11Y_TEXT_NAME_ROP, 0, count, ffi.NULL)
    )
    text = ffi.new("char[]", count[0])
    assert MIMI_SUCCEEDED(
        mimiGetA11yTextROP(node, MIMI_A11Y_TEXT_NAME_ROP, count[0], count, text)
    )
    return utf8(text)


def test_counter_counts_clicks() -> None:
    app = raw_counter.App()
    steps: list[str] = []
    errors: list[BaseException] = []

    # A step per tick of a timer, so the platform shows what the last one
    # did before the next looks.
    def step() -> None:
        if not steps:
            button = query_one(app.window, MIMI_NODE_QUERY_KIND_TEXT_ROP, b"Click me")
            result = mimiPerformA11yActionROP(
                button, MIMI_A11Y_ACTION_ACTIVATE_ROP, 0, ffi.NULL
            )
            assert MIMI_SUCCEEDED(result)
            steps.append("clicked")
        else:
            steps.append(a11y_name(app.label))
            mimiRequestExit(app.instance)

    @ffi.callback("PFN_mimiEventCallback")
    def on_event(event: CData, user_data: CData) -> None:
        # An exception mustn't cross into C: it ends the run, and the test
        # raises it after.
        try:
            raw_counter.handle_event(app, event)
            if event.type == MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
                timer_info = ffi.new(
                    "MimiTimerCreateInfo *",
                    {
                        "type": MIMI_TYPE_TIMER_CREATE_INFO,
                        "flags": MIMI_TIMER_CREATE_REPEAT_BIT,
                        "intervalMilliseconds": 100,
                    },
                )
                timer = ffi.new("MimiTimer *")
                assert MIMI_SUCCEEDED(mimiCreateTimer(app.instance, timer_info, timer))
            elif event.type == MIMI_TYPE_EVENT_DATA_TIMER_FIRED:
                step()
        except BaseException as error:
            errors.append(error)
            mimiRequestExit(app.instance)

    testing = ffi.new("char[]", MIMI_ROP_TESTING_EXTENSION_NAME.encode())
    extensions = ffi.new("const char *[]", [testing])
    app_id = ffi.new("char[]", b"com.example.Counter")
    info = ffi.new(
        "MimiInstanceCreateInfo *",
        {
            "type": MIMI_TYPE_INSTANCE_CREATE_INFO,
            "applicationInfo": {"id": app_id, "apiVersion": MIMI_CURRENT_API_VERSION},
            "enabledExtensionCount": 1,
            "enabledExtensionNames": extensions,
            "pfnEventCallback": on_event,
        },
    )
    instance = ffi.new("MimiInstance *")
    assert MIMI_SUCCEEDED(mimiCreateInstance(info, instance))
    app.instance = instance[0]
    try:
        assert MIMI_SUCCEEDED(mimiRunInstance(app.instance))
    finally:
        mimiDestroyInstance(app.instance)
    if errors:
        raise errors[0]
    assert steps == ["clicked", "Clicked 1 times"]
