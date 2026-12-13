"""Slider: mitsuami's examples/slider.rs.

- Horizontal sliders (without a step, with one, disabled) and vertical
  ones, as each platform draws them.
- A playground: pick the orientation and whether it's enabled, and move
  it.
- A raw platform setting (a native tweak): a different one on each
  platform, since each has its own.
"""

from __future__ import annotations

import ctypes
from typing import Unpack

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
    heading,
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of


def slider(
    value: float,
    /,
    *,
    minimum: float = 0,
    maximum: float = 100,
    step: float = 0,
    **options: Unpack[mi.SliderOptions],
) -> mi.Slider:
    """A slider, its range the default (0 to 100) unless given."""
    options["range"] = (minimum, maximum, step)
    options["value"] = value
    return mi.Slider(**options)


def set_page_increment(scale: int, page: float) -> None:
    """A GTK scale's page increment: how far a wheel notch moves it."""
    adjustment = gtk("gtk_range_get_adjustment", restype=ctypes.c_void_p)(scale)
    gtk("gtk_adjustment_set_page_increment", ctypes.c_double)(adjustment, page)


def wheel(knob: mi.Slider, page: float) -> mi.Slider:
    """`knob`, a wheel notch moving it by `page` on GTK: the backend makes
    the page increment ten steps, the whole range without a step. Qt,
    WinUI and AppKit's wheels are their own."""
    knob.set_native_tweak(mi.Toolkit.GTK, lambda scale: set_page_increment(scale, page))
    return knob


def gallery() -> mi.Node:
    def vertical(name: str, value: float) -> mi.Slider:
        return wheel(slider(value, label=name, orientation=mi.Orientation.VERTICAL), 1)

    return section(
        "Horizontal",
        mi.Grid(
            mi.Text("No step"),
            wheel(slider(30, label="No step"), 1),
            mi.Text("A step of 20"),
            # What a step does is the platform's: tick marks the knob stops
            # at on AppKit, snapping on WinUI, keyboard moves on GTK and Qt.
            wheel(slider(40, step=20, label="A step of 20"), 20),
            mi.Text("Disabled"),
            slider(70, label="Disabled", enabled=False),
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        heading("Vertical"),
        mi.Row(
            vertical("Bass", 20),
            vertical("Mid", 50),
            vertical("Treble", 80),
            gap=mi.Spacing.XL,
            height=140,
        ),
    )


def playground() -> mi.Node:
    """One slider, and its properties to change."""
    value = mi.Text("50")
    # Tall when vertical, as wide as the row when horizontal: sliders take
    # their length from the layout.
    knob = wheel(slider(50, label="Value", grow=1.0), 1)
    knob.number_changed.connect(lambda v: setattr(value, "text", f"{v:.0f}"))

    orientation = mi.Select(
        label="Orientation", options=["Horizontal", "Vertical"], selected=0
    )

    @orientation.selection_changed.connect
    def turn(index: int) -> None:
        vertical = index == 1
        knob.orientation = (
            mi.Orientation.VERTICAL if vertical else mi.Orientation.HORIZONTAL
        )
        knob.height = 140 if vertical else mi.Length.auto()
        knob.grow = 0.0 if vertical else 1.0

    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(knob, "enabled", on))

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Orientation"),
            mi.Row(orientation),
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(knob, value, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native slider."""

    def gtk_tweak(scale: int) -> None:
        gtk("gtk_scale_set_draw_value", ctypes.c_int)(scale, True)
        # A step per wheel notch, as `wheel` does elsewhere.
        set_page_increment(scale, 1)

    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSSliderTypeCircular.
                lambda view: objc(view).setSliderType_(1),
                "AppKit: sliderType circular makes a dial, turned around its centre.",
            ),
        ),
        gtk=Tweak(gtk_tweak, "GTK: draw-value shows the value beside the scale."),
        kde=needs(
            "PySide6",
            Tweak(
                # Slider.SnapAlways.
                qt_set(snapMode=1),
                "Qt Quick: snapMode SnapAlways makes the handle jump from step "
                "to step while dragged.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: TickFrequency and TickPlacement draw tick marks at every step."
        ),
    )
    value = mi.Text("4")
    # As wide as the row, as sliders take their length from the layout;
    # AppKit's dial has a size of its own.
    knob = slider(
        4,
        maximum=10,
        step=1,
        label="Tweaked",
        grow=per_toolkit(macos=0.0, gtk=1.0, kde=1.0, windows=1.0),
    )
    knob.number_changed.connect(lambda v: setattr(value, "text", f"{v:.0f}"))
    return section(
        "A platform option",
        mi.Row(
            tweaked(knob, tweak), value, gap=mi.Spacing.MD, align_items=mi.Align.CENTER
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
