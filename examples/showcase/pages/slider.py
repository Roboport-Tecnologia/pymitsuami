"""Slider: mitsuami's examples/slider.rs.

- Horizontal sliders (without a step, with one, disabled) and vertical
  ones, as each platform draws them.
- A playground: pick the orientation and whether it's enabled, and move
  it.
- A raw platform setting (a native tweak): a different one on each
  platform, since each has its own.
"""

from __future__ import annotations

from typing import Unpack

import mitsuami as mi
from showcase.common import heading, not_ported, per_toolkit, section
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


def gallery() -> mi.Node:
    def vertical(name: str, value: float) -> mi.Slider:
        return slider(value, label=name, orientation=mi.Orientation.VERTICAL)

    return section(
        "Horizontal",
        mi.Grid(
            mi.Text("No step"),
            slider(30, label="No step"),
            mi.Text("A step of 20"),
            # What a step does is the platform's: tick marks the knob stops
            # at on AppKit, snapping on WinUI, keyboard moves on GTK and Qt.
            slider(40, step=20, label="A step of 20"),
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
        # Rust's `wheel()` tweak sets GTK's page increment, so a wheel notch
        # moves the slider a step rather than the whole range.
        not_ported("how far a wheel notch moves a slider on GTK (a native tweak)"),
    )


def playground() -> mi.Node:
    """One slider, and its properties to change."""
    value = mi.Text("50")
    # Tall when vertical, as wide as the row when horizontal: sliders take
    # their length from the layout.
    knob = slider(50, label="Value", grow=1.0)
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
    value = mi.Text("4")
    # As wide as the row, as sliders take their length from the layout;
    # AppKit's dial has a size of its own. Plain here: the tweak isn't
    # ported.
    plain = slider(
        4,
        maximum=10,
        step=1,
        label="Plain",
        grow=per_toolkit(macos=0.0, gtk=1.0, kde=1.0, windows=1.0),
    )
    plain.number_changed.connect(lambda v: setattr(value, "text", f"{v:.0f}"))
    return section(
        "A platform option",
        mi.Row(plain, value, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
