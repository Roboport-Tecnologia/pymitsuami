"""mitsuami.raw against the registry and the header it was compiled with.

cffi checks a struct's layout, and a constant's value, against what the C
compiler saw in the header when the binding first uses it: this uses them
all, so a registry and a header that disagree fail here.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import mitsuami as mi
import ui
from mitsuami import raw
from mitsuami.raw import ffi, lib
from mitsuami_gen.registry import Registry

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def registry() -> Registry:
    folder = ROOT / "registry"
    return Registry.load(folder / "mimi.xml", sorted(folder.glob("mimi_*.xml")))


def test_struct_layouts_match_the_header(registry: Registry) -> None:
    for name in registry.structs:
        assert ffi.sizeof(name) > 0, name


def test_constants_match_the_header(registry: Registry) -> None:
    for group in registry.enums.values():
        for value in group.values:
            assert getattr(lib, value.name) == value.value, value.name
            assert getattr(raw, value.name) == value.value, value.name
    for value in registry.constants:
        if isinstance(value.value, int):
            assert getattr(lib, value.name) == value.value, value.name
        assert getattr(raw, value.name) == value.value, value.name


def test_every_command_is_bound(registry: Registry) -> None:
    for name in registry.commands:
        assert callable(getattr(raw, name)), name


def test_library_is_this_major() -> None:
    version = raw.mimiGetApiVersion()
    assert raw.MIMI_VERSION_MAJOR(version) == raw.API_VERSION[0]
    assert raw.MIMI_VERSION_MAJOR(raw.MIMI_CURRENT_API_VERSION) == raw.API_VERSION[0]


def test_extension_not_enabled_is_unsupported() -> None:
    # No instance has enabled MIMI_ROP_extras: its functions aren't loaded.
    node = ffi.new("MimiNode *")
    result = raw.mimiCreateTextAreaROP(raw.MIMI_NULL_HANDLE, ffi.NULL, node, node)
    assert result == raw.MIMI_ERROR_FUNCTION_UNSUPPORTED


def test_helpers_fill_their_structs() -> None:
    length = raw.mimiLengthSpacing(raw.MIMI_SPACING_LG)
    assert length.unit == raw.MIMI_LENGTH_UNIT_SPACING
    assert length.value == raw.MIMI_SPACING_LG
    edges = raw.mimiEdgesAll(length)
    for side in ("top", "end", "bottom", "start"):
        assert getattr(edges, side).unit == raw.MIMI_LENGTH_UNIT_SPACING
    color = raw.mimiColorRgba(1, 2, 3, 4)
    assert (color.semantic, color.r, color.a) == (raw.MIMI_SEMANTIC_COLOR_NONE, 1, 4)


def test_a_node_listener_hears_first_and_last() -> None:
    # As a plug-in follows its nodes: its listener hears each event before
    # the app's callback, NODE_DESTROYED last, and its data is found by its
    # function alone.
    heard: list[str] = []
    found: list[object] = []

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        heard.append(f"listener {ffi.from_handle(user_data)} {event.type}")

    data = ffi.new_handle("button")

    def steps() -> Iterator[None]:
        button = mi.Button("Press")
        button.clicked.connect(lambda: heard.append("app clicked"))
        assert raw.MIMI_SUCCEEDED(
            raw.mimiAddNodeListener(button.handle, listener, data)
        )
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
        flag = ffi.new("MimiBool32 *")
        got = ffi.new("void **")
        raw.mimiGetNodeListenerData(button.handle, listener, flag, got)
        found.append((bool(flag[0]), ffi.from_handle(got[0])))
        yield
        ui.click(ui.by_text(window, "Press"))
        yield
        button.destroy()
        yield
        yield

    ui.run_steps(steps)
    clicked = f"listener button {raw.MIMI_TYPE_EVENT_DATA_CLICKED}"
    destroyed = f"listener button {raw.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED}"
    assert found == [(True, "button")]
    assert heard.index(clicked) < heard.index("app clicked")
    assert heard[-1] == destroyed
