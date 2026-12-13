"""What the showcase's pages share: a heading, and picking what differs
per toolkit (an icon's name, mostly), as Rust's `platform!` does."""

from __future__ import annotations

import functools
import sys
from typing import Literal

import mitsuami as mi
from mitsuami import raw
from mitsuami.raw import ffi

type Toolkit = Literal["appkit", "winui", "gtk", "qt"]


@functools.cache
def toolkit() -> Toolkit:
    """The toolkit the library runs on.

    The C API has no call for it yet (ARCHITECTURE §6, asked for as
    mimiGetToolkit). Until then: the OS on macOS and Windows; on Linux,
    the one native extension the library holds, MIMI_ROP_gtk_native or
    MIMI_ROP_qt_native, which a library has exactly one of."""
    if sys.platform == "darwin":
        return "appkit"
    if sys.platform == "win32":
        return "winui"
    count = ffi.new("uint32_t *")
    raw.mimiEnumerateInstanceExtensionProperties(0, count, ffi.NULL)
    properties = ffi.new("MimiExtensionProperties[]", count[0])
    for i in range(count[0]):
        properties[i].type = raw.MIMI_TYPE_EXTENSION_PROPERTIES
    raw.mimiEnumerateInstanceExtensionProperties(count[0], count, properties)
    names = {raw.utf8(properties[i].extensionName) for i in range(count[0])}
    return "qt" if "MIMI_ROP_qt_native" in names else "gtk"


def per_toolkit[T](*, macos: T, gtk: T, kde: T, windows: T) -> T:
    """What this toolkit takes, as Rust's `platform!` picks it."""
    return {"appkit": macos, "gtk": gtk, "qt": kde, "winui": windows}[toolkit()]


def heading(text: str) -> mi.Text:
    return mi.Text(text, text_style=mi.TextStyle.HEADLINE)


def section(title: str, *children: mi.Node) -> mi.Column:
    """A heading and what's under it, as every page's sections are."""
    return mi.Column(heading(title), *children, gap=mi.Spacing.MD)


def page(*sections: mi.Node) -> mi.Column:
    """A page: its sections, padded, apart."""
    return mi.Column(*sections, padding=mi.Spacing.XL, gap=mi.Spacing.XL)


def caption(text: str) -> mi.Text:
    return mi.Text(text, text_style=mi.TextStyle.CAPTION)


def not_ported(what: str) -> mi.Text:
    """A part of a Rust example the Python port leaves out, and why."""
    return caption(f"Not in the Python port yet: {what}.")
