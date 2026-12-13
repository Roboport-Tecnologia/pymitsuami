"""A window with a button that counts its clicks, on the C API alone.

libmitsuami's examples/counter/counter.c, line by line on mitsuami.raw.
examples/counter.py is the same on the Pythonic layer.

    python examples/raw_counter.py
"""

from __future__ import annotations

import sys

from mitsuami.raw import *
from mitsuami.raw import CData, ffi, utf8


class App:
    def __init__(self) -> None:
        self.instance: CData = MIMI_NULL_HANDLE
        self.window: CData = MIMI_NULL_HANDLE
        self.label: CData = MIMI_NULL_HANDLE
        self.clicks = 0
        # What the instance's userData points to: cffi's handle to this
        # object, alive as long as the object is.
        self.handle = ffi.new_handle(self)


def build(app: App) -> None:
    window = ffi.new("MimiNode *")
    title = ffi.new("char[]", b"Counter")
    window_info = ffi.new(
        "MimiWindowCreateInfo *",
        {
            "type": MIMI_TYPE_WINDOW_CREATE_INFO,
            "title": title,
            "size": {"width": 320, "height": 0},
            "sizing": MIMI_WINDOW_SIZING_FIT_CONTENT_HEIGHT,
        },
    )
    mimiCreateWindow(app.instance, window_info, window)
    app.window = window[0]

    # A column, laid out from the start: the layout is chained on.
    layout = ffi.new(
        "MimiLayoutInfo *",
        {
            "type": MIMI_TYPE_LAYOUT_INFO,
            "mask": MIMI_LAYOUT_GAP_BIT | MIMI_LAYOUT_PADDING_BIT,
            "gap": mimiLengthSpacing(MIMI_SPACING_MD),
            "padding": mimiEdgesAll(mimiLengthSpacing(MIMI_SPACING_LG)),
        },
    )
    # Each node is made in its parent, top-down.
    column = ffi.new("MimiNode *")
    column_info = ffi.new(
        "MimiNodeCreateInfo *",
        {
            "type": MIMI_TYPE_NODE_CREATE_INFO,
            "next": layout,
            "kind": MIMI_NODE_KIND_CONTAINER,
            "parent": window[0],
        },
    )
    mimiCreateNode(app.instance, column_info, column)

    label = ffi.new("MimiNode *")
    label_text = ffi.new("char[]", b"Not clicked yet")
    label_info = ffi.new(
        "MimiNodeCreateInfo *",
        {
            "type": MIMI_TYPE_NODE_CREATE_INFO,
            "kind": MIMI_NODE_KIND_TEXT,
            "parent": column[0],
            "text": label_text,
        },
    )
    mimiCreateNode(app.instance, label_info, label)
    app.label = label[0]

    button = ffi.new("MimiNode *")
    button_text = ffi.new("char[]", b"Click me")
    button_info = ffi.new(
        "MimiNodeCreateInfo *",
        {
            "type": MIMI_TYPE_NODE_CREATE_INFO,
            "kind": MIMI_NODE_KIND_BUTTON,
            "parent": column[0],
            "text": button_text,
        },
    )
    mimiCreateNode(app.instance, button_info, button)


def handle_event(app: App, event: CData) -> None:
    if event.type == MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
        build(app)
    elif event.type == MIMI_TYPE_EVENT_DATA_CLICKED:
        app.clicks += 1
        text = f"Clicked {app.clicks} times".encode()
        mimiSetTextProperty(app.label, MIMI_TEXT_PROPERTY_TEXT, text)


@ffi.callback("PFN_mimiEventCallback")
def on_event(event: CData, user_data: CData) -> None:
    handle_event(ffi.from_handle(user_data), event)


# Why a call failed: the library says so here, while the call returns its
# code.
@ffi.callback("PFN_mimiDebugMessengerCallback")
def on_message(severity: int, data: CData, user_data: CData) -> None:
    print(f"mitsuami: {utf8(data.functionName)}: {utf8(data.message)}", file=sys.stderr)


def main() -> int:
    app = App()
    messenger = ffi.new(
        "MimiDebugMessengerCreateInfo *",
        {"type": MIMI_TYPE_DEBUG_MESSENGER_CREATE_INFO, "pfnUserCallback": on_message},
    )
    app_id = ffi.new("char[]", b"com.example.Counter")
    app_name = ffi.new("char[]", b"Counter")
    info = ffi.new(
        "MimiInstanceCreateInfo *",
        {
            "type": MIMI_TYPE_INSTANCE_CREATE_INFO,
            "next": messenger,
            "applicationInfo": {
                "id": app_id,
                "name": app_name,
                "apiVersion": MIMI_CURRENT_API_VERSION,
            },
            "pfnEventCallback": on_event,
            "userData": app.handle,
        },
    )
    instance = ffi.new("MimiInstance *")
    result = mimiCreateInstance(info, instance)
    app.instance = instance[0]
    if MIMI_SUCCEEDED(result):
        result = mimiRunInstance(app.instance)
    mimiDestroyInstance(app.instance)
    if MIMI_FAILED(result):
        name = ffi.new("char[]", MIMI_MAX_RESULT_STRING_SIZE)
        mimiResultToString(result, name)
        print(f"mitsuami: {utf8(name)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
