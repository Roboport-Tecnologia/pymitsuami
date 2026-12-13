"""Switch: mitsuami's examples/switch.rs.

- Off and on, enabled and disabled. Switches draw no caption on most
  platforms, so each sits beside a `Text`; the label is its accessible
  name.
- A playground: the switch, and its properties to change.
- A raw platform setting (a native tweak). Switches have no semantic
  options past on and off: what platforms offer is each one's own.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import caption, heading, not_ported, section
from showcase.common import page as page_of


def setting(text: str | mi.Text, switch: mi.Switch) -> mi.Row:
    """A caption and a switch, as settings screens pair them."""
    label = mi.Text(text, grow=1.0) if isinstance(text, str) else text
    return mi.Row(label, switch, gap=mi.Spacing.MD, align_items=mi.Align.CENTER)


def gallery() -> mi.Node:
    return mi.Column(
        heading("States"),
        setting("Off", mi.Switch("Off")),
        setting("On", mi.Switch("On", checked=True)),
        setting("Off, disabled", mi.Switch("Off, disabled", enabled=False)),
        setting("On, disabled", mi.Switch("On, disabled", checked=True, enabled=False)),
        gap=mi.Spacing.SM,
    )


def playground() -> mi.Node:
    """One switch, and its properties to change."""
    switch = mi.Switch("Wi-Fi", checked=True)
    name = mi.Text("Wi-Fi", grow=1.0)
    flipped = caption("Not flipped yet")
    flips = 0

    label = mi.TextInput("Wi-Fi", a11y_label="Label")
    on = mi.Checkbox("On", checked=True)
    enabled = mi.Checkbox("Enabled", checked=True)

    @label.text_changed.connect
    def relabel(text: str) -> None:
        switch.text = text
        name.text = text

    on.toggled.connect(lambda value: setattr(switch, "checked", value))
    enabled.toggled.connect(lambda value: setattr(switch, "enabled", value))

    @switch.toggled.connect
    def flip(value: bool) -> None:
        nonlocal flips
        flips += 1
        on.checked = value
        flipped.text = "Flipped once" if flips == 1 else f"Flipped {flips} times"

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Label"),
            label,
            mi.Text("On"),
            on,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        setting(name, switch),
        flipped,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native switch."""
    return mi.Column(
        heading("A platform option"),
        setting("Plain", mi.Switch("Plain", checked=True)),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
        gap=mi.Spacing.SM,
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
