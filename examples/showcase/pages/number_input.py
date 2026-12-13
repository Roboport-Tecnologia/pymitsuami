"""NumberInput: mitsuami's examples/number_input.rs.

- Spin boxes (small and large ranges, a step, disabled), as each platform
  draws them.
- A playground: set the range and step, and whether it's enabled.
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
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of


def number_input(
    value: float,
    /,
    *,
    minimum: float = 0,
    maximum: float = 100,
    step: float = 0,
    **options: Unpack[mi.NumberInputOptions],
) -> mi.NumberInput:
    """A spin box, its range the default (0 to 100) unless given."""
    options["range"] = (minimum, maximum, step)
    options["value"] = value
    return mi.NumberInput(**options)


def gallery() -> mi.Node:
    return section(
        "Spin boxes",
        mi.Grid(
            mi.Text("Copies (1 to 99)"),
            number_input(2, minimum=1, maximum=99, label="Copies"),
            # GTK sizes a spin box for its range's widest number.
            mi.Text("Memory, MB (16 to 4096, by 16)"),
            number_input(512, minimum=16, maximum=4096, step=16, label="Memory"),
            mi.Text("Disabled"),
            number_input(7, label="Disabled", enabled=False),
            columns=[mi.Track.max_content(), mi.Track.max_content()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
    )


def playground() -> mi.Node:
    """One spin box, and its properties to change."""
    said = mi.Text("The app has 10")
    value = number_input(10, maximum=100, step=1, label="Value")
    maximum = number_input(100, minimum=1, maximum=100_000, label="Maximum")
    step = number_input(1, minimum=1, maximum=1000, label="Step")

    def show(number: float) -> None:
        said.text = f"The app has {number:.0f}"

    def set_range(_: float) -> None:
        # The range clamps the value, as Rust's does: `value` reads it.
        value.range = (0, maximum.value, step.value)
        show(value.value)

    maximum.number_changed.connect(set_range)
    step.number_changed.connect(set_range)
    value.number_changed.connect(show)

    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(value, "enabled", on))
    wraps = mi.Switch("Wraps round")
    wraps.toggled.connect(lambda on: setattr(value, "wrap_around", on))

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Maximum"),
            maximum,
            mi.Text("Step"),
            step,
            mi.Text("Enabled"),
            enabled,
            mi.Text("Wraps round"),
            wraps,
            mi.Text("Value"),
            value,
            columns=[mi.Track.max_content(), mi.Track.max_content()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        said,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native spin box."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # mitsuami's NumberField: its field, added before its stepper.
                # NSTextFieldRoundedBezel.
                lambda view: objc(view).subviews()[0].setBezelStyle_(1),
                "AppKit: the rounded bezel style gives the field round ends.",
            ),
        ),
        gtk=Tweak(
            # A GtkSpinButton. GTK_ORIENTATION_VERTICAL.
            lambda widget: gtk("gtk_orientable_set_orientation", ctypes.c_int)(
                widget, 1
            ),
            "GTK: a vertical spin button puts its buttons above and below the number.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(wheelEnabled=True),
                "Qt Quick: wheelEnabled lets the mouse wheel change the number "
                "under the pointer.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: compact spin buttons show in a pop-up while the box has focus."
        ),
    )
    value = mi.Text("5")
    number = number_input(5, minimum=1, maximum=10, label="Tweaked")
    number.number_changed.connect(lambda v: setattr(value, "text", f"{v:.0f}"))
    return section(
        "A platform option",
        mi.Row(
            tweaked(number, tweak),
            value,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
