"""Checkbox: mitsuami's examples/checkbox.rs.

- Every state, enabled and disabled: what the semantic properties look like
  on this platform.
- A playground: pick the label, and whether it's checked, mixed and
  enabled. Click the box to see where it lands from the mixed state.
- "Select all": what the mixed state is for.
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


def gallery() -> mi.Node:
    """Unchecked, checked and mixed, then the same disabled."""

    def row(enabled: bool) -> mi.Row:
        return mi.Row(
            mi.Checkbox("Unchecked", enabled=enabled),
            mi.Checkbox("Checked", checked=True, enabled=enabled),
            mi.Checkbox("Mixed", mixed=True, enabled=enabled),
            gap=mi.Spacing.LG,
        )

    return section("States", row(True), row(False))


def playground() -> mi.Node:
    """One checkbox, and its properties to change."""
    box = mi.Checkbox("Show hidden files", mixed=True)
    last = caption("Not clicked yet")

    label = mi.TextInput("Show hidden files", a11y_label="Label")
    label.text_changed.connect(lambda text: setattr(box, "text", text))
    checked = mi.Switch("Checked")
    checked.toggled.connect(lambda on: setattr(box, "checked", on))
    mixed = mi.Switch("Mixed", checked=True)
    mixed.toggled.connect(lambda on: setattr(box, "mixed", on))
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(box, "enabled", on))

    # A click leaves the mixed state wherever the platform lands.
    @box.toggled.connect
    def clicked(value: bool) -> None:
        checked.checked = value
        box.mixed = False
        mixed.checked = False
        last.text = "Last click checked it" if value else "Last click unchecked it"

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Label"),
            label,
            mi.Text("Checked"),
            checked,
            mi.Text("Mixed"),
            mixed,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(box, last, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def select_all() -> mi.Node:
    """A box that checks the others: mixed while only some are."""
    names = ["Apples", "Pears", "Plums"]
    fruit = [mi.Checkbox(name, checked=i == 0) for i, name in enumerate(names)]
    everything = mi.Checkbox("All fruit")

    def update() -> None:
        on = [f.checked for f in fruit]
        everything.checked = all(on)
        everything.mixed = any(on) and not all(on)

    @everything.toggled.connect
    def check_all(checked: bool) -> None:
        for f in fruit:
            f.checked = checked
        update()

    for f in fruit:
        f.toggled.connect(lambda _: update())
    update()
    return mi.Column(
        heading("Select all"),
        everything,
        mi.Column(
            *fruit, padding=mi.Edges.symmetric(0, mi.Spacing.XL), gap=mi.Spacing.SM
        ),
        gap=mi.Spacing.SM,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native checkbox."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSImageTrailing.
                lambda view: objc(view).setImagePosition_(8),
                "AppKit: imagePosition trailing puts the box after its label.",
            ),
        ),
        gtk=Tweak(
            lambda button: gtk("gtk_widget_add_css_class", ctypes.c_char_p)(
                button, b"selection-mode"
            ),
            "GTK: the selection-mode style class, which themes draw as a round check.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(spacing=24.0),
                "Qt Quick: a spacing of 24 puts more room between the box and its "
                "label.",
            ),
        ),
        windows=windows_tweak("WinUI: a CornerRadius of 10 makes the box round."),
    )
    return section(
        "A platform option",
        mi.Row(
            mi.Checkbox("Plain", checked=True),
            tweaked(mi.Checkbox("Tweaked", checked=True), tweak),
            gap=mi.Spacing.LG,
            align_items=mi.Align.CENTER,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), select_all(), platform_option())
