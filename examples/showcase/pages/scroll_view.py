"""Scroll view: mitsuami's examples/scroll_view.rs.

- Scroll views along each axis: a vertical list of rows, a horizontal
  strip, and a grid that scrolls both ways.
- A playground: hide the scroll bars (it still scrolls), and watch the
  offset as it scrolls.
- A raw platform setting, through `.native()`. Scroll bars are the one
  option every platform shares: the rest is each one's own.
"""

from __future__ import annotations

import ctypes

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
    needs,
    objc,
    per_toolkit,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of


def rows(count: int) -> list[mi.Node]:
    return [mi.Text(f"Row {i}") for i in range(1, count + 1)]


def tile(label: str) -> mi.Node:
    """A tile for the horizontal and two-way scroll views."""
    return mi.Column(
        mi.Text(label),
        width=72,
        height=48,
        justify_content=mi.Justify.CENTER,
        align_items=mi.Align.CENTER,
    )


def gallery() -> mi.Node:
    strip = [tile(f"{i}") for i in range(1, 13)]
    grid = [tile(f"{i // 8 + 1},{i % 8 + 1}") for i in range(48)]
    return section(
        "Axes",
        mi.Row(
            mi.Column(
                caption("Vertical"),
                mi.ScrollView(
                    mi.Column(*rows(20), gap=mi.Spacing.XS), width=160, height=120
                ),
                gap=mi.Spacing.SM,
            ),
            # Without a minimum width of 0, the column is as wide as the
            # widest content in it (as in CSS), and the scroll views in it
            # with it: they'd have nothing to scroll.
            mi.Column(
                caption("Horizontal"),
                mi.ScrollView(
                    mi.Row(*strip, gap=mi.Spacing.SM),
                    axes=mi.ScrollAxes.HORIZONTAL,
                    height=56,
                ),
                caption("Both"),
                mi.ScrollView(
                    mi.Grid(*grid, columns=[72] * 8, gap=mi.Spacing.SM),
                    axes=mi.ScrollAxes.BOTH,
                    height=120,
                ),
                gap=mi.Spacing.SM,
                grow=1,
                min_width=0,
            ),
            gap=mi.Spacing.LG,
            align_items=mi.Align.START,
        ),
    )


def playground() -> mi.Node:
    """One scroll view, its scroll bars to turn off, and its offset."""
    offset = caption("Scrolled to 0")
    view = mi.ScrollView(
        mi.Column(*rows(40), gap=mi.Spacing.XS),
        height=120,
        on_scrolled=lambda p: setattr(offset, "text", f"Scrolled to {p.y:.0f}"),
    )
    bars = mi.Switch(
        "Scroll bars",
        checked=True,
        on_toggled=lambda on: setattr(view, "scroll_bars", on),
    )
    return section(
        "Try it",
        mi.Row(
            mi.Text("Scroll bars"),
            bars,
            offset,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        view,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native scroll
    view."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSBezelBorder.
                lambda view: objc(view).setBorderType_(2),
                "AppKit: borderType bezel draws a sunken border around the scroll "
                "view.",
            ),
        ),
        gtk=Tweak(
            lambda widget: gtk(
                "gtk_scrolled_window_set_overlay_scrolling", ctypes.c_int
            )(widget, False),
            "GTK: overlay-scrolling off gives classic scroll bars, beside the "
            "content and always shown.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                wheel_step,
                "Kirigami: WheelHandler's verticalStepSize sets how far a wheel "
                "notch scrolls: one line here, instead of the system's three.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: IsScrollInertiaEnabled off stops a touch or touchpad scroll as "
            "soon as you let go."
        ),
    )
    return section(
        "A platform option",
        mi.Row(
            mi.ScrollView(
                mi.Column(*rows(20), gap=mi.Spacing.XS), width=160, height=120
            ),
            tweaked(
                mi.ScrollView(
                    mi.Column(*rows(20), gap=mi.Spacing.XS), width=160, height=120
                ),
                tweak,
            ),
            gap=mi.Spacing.LG,
        ),
        caption(tweak.about),
    )


def wheel_step(address: int) -> None:
    """Qt: one line a wheel notch, on the scroll view's WheelHandler."""
    # Optional: only Qt builds need them, and `needs` checks first.
    from PySide6.QtCore import QObject  # ty: ignore[import-not-found]
    from shiboken6 import wrapInstance  # ty: ignore[import-not-found]

    # The desktop style's Kirigami.WheelHandler, the one object with this
    # property, as Rust's `QmlObject::find` looks for it.
    for child in wrapInstance(address, QObject).findChildren(QObject):
        if str(child.property("scrollFlickableTarget")).lower() == "true":
            child.setProperty("verticalStepSize", 20.0)
            return


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
