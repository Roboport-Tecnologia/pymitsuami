"""The showcase's pages, in its sidebar's sections, as the Rust showcase
(mitsuami's examples/showcase) lists them: each page is the Python port of
one of mitsuami's examples (crates/mitsuami/examples/*.rs, and the GPU
surface's examples/gpu-surface)."""

from __future__ import annotations

import importlib
from dataclasses import dataclass

import mitsuami as mi


@dataclass(frozen=True)
class Example:
    title: str
    module: str  # The page's module here, after the Rust example's file.
    function: str = "page"

    def build(self) -> mi.Node:
        module = importlib.import_module(f"showcase.pages.{self.module}")
        node = getattr(module, self.function)()
        assert isinstance(node, mi.Node), f"{self.module}.{self.function}"
        return node


SECTIONS: list[tuple[str, list[Example]]] = [
    (
        "Controls",
        [
            Example("Button", "button"),
            Example("Checkbox", "checkbox"),
            Example("Switch", "switch"),
            Example("Slider", "slider"),
            Example("Number input", "number_input"),
            Example("Colour well", "color_well"),
            Example("Select", "select"),
            Example("Radio group", "radio_group"),
            Example("Menu button", "menu_button"),
            Example("Split button", "split_button"),
        ],
    ),
    (
        "Text",
        [
            Example("Text", "text"),
            Example("Text input", "text_input"),
            Example("Password input", "password_input"),
            Example("Search input", "search_input"),
            Example("Text area", "text_area"),
            Example("Languages", "languages"),
        ],
    ),
    (
        "Images and status",
        [
            Example("Icon", "icon", "library"),
            Example("Image", "image"),
            Example("Progress", "progress"),
            Example("Spinner", "spinner"),
            Example("GPU surface", "gpu_surface"),
        ],
    ),
    (
        "Containers",
        [
            Example("Group", "group", "settings"),
            Example("Grid", "grid"),
            Example("Separator", "separator"),
            Example("List", "list"),
            Example("Moving rows", "row_moves"),
            Example("Table", "table"),
            Example("Tree", "tree"),
            Example("Scroll view", "scroll_view"),
            Example("Split", "split"),
            Example("Tabs", "tabs", "preferences"),
            Example("Document tabs", "document_tabs", "notepad"),
            Example("Measurements", "measurements", "content"),
        ],
    ),
    (
        "Windows and menus",
        [
            Example("Toolbar", "toolbar", "launcher"),
            Example("Menus", "menus", "launcher"),
            Example("Context menu", "context_menu"),
            Example("Popover", "popover"),
            Example("Tooltip", "tooltip"),
            Example("Hover", "hover"),
            Example("Windows", "windows"),
        ],
    ),
    (
        "Keyboard",
        [
            Example("Keys", "keys"),
            Example("Shortcuts", "shortcuts"),
            Example("Focus", "focus"),
        ],
    ),
    (
        "Files",
        [
            Example("File icon", "file_icon"),
            Example("Trash", "trash"),
            Example("Open in another app", "launch"),
            Example("Dragging files out", "file_drag"),
            Example("File drop", "file_drop", "window"),
        ],
    ),
]

EXAMPLES: list[Example] = [e for _, examples in SECTIONS for e in examples]
