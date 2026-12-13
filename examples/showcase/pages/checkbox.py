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

import mitsuami as mi
from showcase.common import caption, heading, not_ported, section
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
    return section(
        "A platform option",
        mi.Row(mi.Checkbox("Plain", checked=True), gap=mi.Spacing.LG),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), select_all(), platform_option())
