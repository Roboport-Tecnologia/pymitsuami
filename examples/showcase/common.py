"""What the showcase's pages share: a heading, picking what differs per
toolkit (an icon's name, mostly), as Rust's `platform!` does, and native
tweaks."""

from __future__ import annotations

import ctypes
import importlib.util
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any

import mitsuami as mi


def per_toolkit[T](*, macos: T, gtk: T, kde: T, windows: T) -> T:
    """What this toolkit takes, as Rust's `platform!` picks it."""
    return {
        mi.Toolkit.APPKIT: macos,
        mi.Toolkit.GTK: gtk,
        mi.Toolkit.QT: kde,
        mi.Toolkit.WINUI: windows,
    }[mi.toolkit()]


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


# ── Native tweaks ───────────────────────────────────────────────────────────
#
# A tweak gets the node's native object's address (mi.Node.set_native_tweak).
# Rust's get the toolkit's typed object; here each toolkit's arm reaches it
# as Python can: GTK through ctypes on libgtk and libadwaita, which the
# library has loaded already; AppKit through PyObjC; Qt through PySide6,
# which must be built against the same Qt as the library (the system's,
# not a wheel's own copy). Without the binding, the arm says so instead.


@dataclass(frozen=True)
class Tweak:
    """A page's platform option on this toolkit: what it runs on the native
    object (None: not here), and what it does, for the caption."""

    run: Callable[[int], object] | None
    about: str


def tweaked[N: mi.Node](node: N, tweak: Tweak) -> N:
    """`node`, with `tweak` run on its native object."""
    if tweak.run is not None:
        node.set_native_tweak(mi.toolkit(), tweak.run)
    return node


def needs(module: str, tweak: Tweak) -> Tweak:
    """`tweak`, or a caption saying it needs `module` where it's missing."""
    if importlib.util.find_spec(module) is not None:
        return tweak
    return Tweak(None, f"{tweak.about} (Needs {module}, which isn't installed.)")


def windows_tweak(about: str) -> Tweak:
    """WinUI's arm: no Python binding wraps a raw WinUI element yet."""
    return Tweak(
        None,
        f"{about} (Not in the Python port: no Python binding wraps a WinUI "
        "element from its pointer.)",
    )


@cache
def _library(name: str) -> ctypes.CDLL:
    return ctypes.CDLL(name)


def gtk(function: str, *argtypes: Any, restype: Any = None) -> Callable[..., Any]:
    """A GTK 4 function, through ctypes: the widget is a `c_void_p`."""
    f = getattr(_library("libgtk-4.so.1"), function)
    f.argtypes = [ctypes.c_void_p, *argtypes]
    f.restype = restype
    return f


def adw(function: str, *argtypes: Any, restype: Any = None) -> Callable[..., Any]:
    """A libadwaita function, through ctypes."""
    f = getattr(_library("libadwaita-1.so.0"), function)
    f.argtypes = [ctypes.c_void_p, *argtypes]
    f.restype = restype
    return f


def qt_set(**properties: object) -> Callable[[int], object]:
    """A Qt tweak that sets QML properties on the item, as Rust's
    `QmlObject::set_bool` and `set_real` do."""

    def run(address: int) -> None:
        # Optional: only Qt builds need them, and `needs` checks first.
        from PySide6.QtCore import QObject  # ty: ignore[import-not-found]
        from shiboken6 import wrapInstance  # ty: ignore[import-not-found]

        item = wrapInstance(address, QObject)
        for name, value in properties.items():
            item.setProperty(name, value)

    return run


def objc(address: int) -> Any:
    """The AppKit view at `address`, through PyObjC."""
    # Optional: only macOS needs it, and `needs` checks first.
    import objc as pyobjc  # ty: ignore[import-not-found]

    return pyobjc.objc_object(c_void_p=address)
