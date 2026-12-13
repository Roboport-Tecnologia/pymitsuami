"""Radio group: mitsuami's examples/radio_group.rs.

- A few groups: none chosen, one chosen, and disabled.
- A playground: edit the options, choose one, clear the choice, turn it
  off.
- A raw platform setting (a native tweak). Radio groups have no semantic
  options past their options and choice: what platforms offer is each
  one's own.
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
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of

SIZES = ["Small", "Medium", "Large"]
NONE = -1  # No option chosen: Rust's `selected=None`.


def labelled(text: str, group: mi.RadioGroup) -> mi.Column:
    """A group under its caption: groups draw none, so the label is only the
    accessible name."""
    return mi.Column(mi.Text(text), group, gap=mi.Spacing.XS)


def gallery() -> mi.Node:
    return section(
        "Radio groups",
        mi.Row(
            labelled("None chosen", mi.RadioGroup(label="None chosen", options=SIZES)),
            labelled(
                "Chosen", mi.RadioGroup(label="Chosen", options=SIZES, selected=1)
            ),
            labelled(
                "Disabled",
                mi.RadioGroup(
                    label="Disabled", options=SIZES, selected=2, enabled=False
                ),
            ),
            gap=mi.Spacing.XL,
            align_items=mi.Align.START,
        ),
    )


def options_of(text: str) -> list[str]:
    return [o.strip() for o in text.split(",") if o.strip()]


def playground() -> mi.Node:
    """One group, and its properties to change."""
    first = "Red, Green, Blue"
    group = mi.RadioGroup(label="Color", options=options_of(first))
    chosen = caption("None chosen")

    def show() -> None:
        options = group.options
        index = group.selected
        if 0 <= index < len(options):
            chosen.text = f"Chosen: {options[index]}"
        else:
            chosen.text = "None chosen"

    text = mi.TextInput(first, a11y_label="Options", placeholder="Comma-separated")

    @text.text_changed.connect
    def edit(value: str) -> None:
        # Rust keeps its chosen index as the options change, past the end
        # too. Here it's set again, or none past the end.
        index = group.selected
        options = options_of(value)
        group.options = options
        group.selected = index if index < len(options) else NONE
        show()

    group.selection_changed.connect(lambda _: show())
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(group, "enabled", on))

    def clear() -> None:
        group.selected = NONE
        show()

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Options"),
            text,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        group,
        mi.Row(
            mi.Button("Clear", on_clicked=clear),
            chosen,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native group."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # An NSStackView. NSUserInterfaceLayoutOrientationHorizontal.
                lambda view: objc(view).setOrientation_(0),
                "AppKit: a horizontal stack view puts the buttons side by side.",
            ),
        ),
        gtk=Tweak(
            # A GtkBox. GTK_ORIENTATION_HORIZONTAL.
            lambda widget: gtk("gtk_orientable_set_orientation", ctypes.c_int)(
                widget, 0
            ),
            "GTK: a horizontal box puts the buttons side by side.",
        ),
        kde=needs(
            "PySide6",
            Tweak(qt_set(spacing=0), "Qt Quick: the column's spacing, here none."),
        ),
        windows=windows_tweak(
            "WinUI: Header draws a caption above the buttons, WinUI's own way to "
            "label them."
        ),
    )
    return section(
        "A platform option",
        mi.Row(
            mi.RadioGroup(label="Plain", options=SIZES, selected=1),
            tweaked(mi.RadioGroup(label="Tweaked", options=SIZES, selected=1), tweak),
            gap=mi.Spacing.XL,
            align_items=mi.Align.START,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
