"""ColorWell: mitsuami's examples/color_well.rs.

- Colour wells (a few colours, disabled), as each platform draws them.
- A playground: pick a colour, or set one from the app (which reports
  nothing), and turn the well off.
- A raw platform setting (a native tweak): a different one on each
  platform, since each has its own.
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


def hex_of(color: mi.Color | None) -> str:
    """A fixed colour as #RRGGBB; a semantic one has none."""
    if color is None or color.semantic != mi.SemanticColor.NONE:
        return ""
    return color.hex.upper()


def gallery() -> mi.Node:
    return section(
        "Colour wells",
        mi.Grid(
            mi.Text("Blue"),
            mi.ColorWell(label="Blue", color=mi.Color.rgba(0, 120, 215)),
            mi.Text("Orange"),
            mi.ColorWell(label="Orange", color=mi.Color.rgba(255, 140, 0)),
            mi.Text("Disabled"),
            mi.ColorWell(
                label="Disabled", color=mi.Color.rgba(16, 124, 16), enabled=False
            ),
            columns=[mi.Track.max_content(), mi.Track.max_content()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
    )


def playground() -> mi.Node:
    """One well, bound to the app's colour, which the buttons set."""
    start = mi.Color.rgba(0, 120, 215)
    well = mi.ColorWell(label="Colour", color=start)
    hex_text = mi.Text(hex_of(start), font_weight=mi.FontWeight.BOLD, text_color=start)
    # The app's sets aren't picks: only the user's count.
    picked = caption("Picked 0 time(s)")
    picks = 0

    def show(color: mi.Color) -> None:
        hex_text.text = hex_of(color)
        hex_text.text_color = color

    @well.color_changed.connect
    def pick(color: mi.Color) -> None:
        nonlocal picks
        picks += 1
        picked.text = f"Picked {picks} time(s)"
        show(color)

    def button(name: str, color: mi.Color) -> mi.Button:
        def set_color() -> None:
            well.color = color
            show(color)

        return mi.Button(name, on_clicked=set_color)

    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(well, "enabled", on))

    return section(
        "Try it",
        mi.Row(well, hex_text, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        mi.Row(
            mi.Text("Set from the app:"),
            button("Red", mi.Color.rgba(232, 17, 35)),
            button("Green", mi.Color.rgba(0, 204, 106)),
            button("Purple", mi.Color.rgba(107, 105, 214)),
            gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        enabled,
        picked,
    )


def set_dialog_title(button: int) -> None:
    """Titles the dialog the GTK button opens, if it has one."""
    dialog = gtk("gtk_color_dialog_button_get_dialog", restype=ctypes.c_void_p)(button)
    if dialog:
        gtk("gtk_color_dialog_set_title", ctypes.c_char_p)(dialog, b"Pick a Highlight")


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native well."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSColorWellStyleExpanded.
                lambda view: objc(view).setColorWellStyle_(2),
                "AppKit: the expanded style adds a button for the colour panel "
                "beside the swatch.",
            ),
        ),
        gtk=Tweak(set_dialog_title, "GTK: the colour dialog takes the app's title."),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(flat=True),
                "Qt Quick: a flat button shows only its swatch until the pointer "
                "is over it.",
            ),
        ),
        windows=windows_tweak("WinUI: a corner radius makes the button a pill."),
    )
    start = mi.Color.rgba(255, 185, 0)
    hex_text = mi.Text(hex_of(start))
    well = mi.ColorWell(
        label="Highlight",
        color=start,
        on_color_changed=lambda c: setattr(hex_text, "text", hex_of(c)),
    )
    return section(
        "A platform option",
        mi.Row(
            tweaked(well, tweak),
            hex_text,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
