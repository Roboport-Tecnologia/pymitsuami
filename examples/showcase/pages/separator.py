"""Separator: mitsuami's examples/separator.rs.

- Lines between groups of settings, across the column.
- Vertical lines between groups of buttons in a row.
- A playground: turn a bar of buttons from a row to a column, and its
  separators with it.
- A raw platform setting (a native tweak): a different one on each
  platform that has one.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import not_ported, section
from showcase.common import page as page_of


def gallery() -> mi.Node:
    return section(
        "Between groups",
        mi.Checkbox("Start with sound"),
        mi.Checkbox("Pause in the background"),
        mi.Separator(),
        mi.Checkbox("Check for updates"),
        mi.Separator(),
        mi.Row(
            mi.Button("Cut"),
            mi.Button("Copy"),
            mi.Button("Paste"),
            mi.Separator(orientation=mi.Orientation.VERTICAL),
            mi.Button("Undo"),
            mi.Button("Redo"),
            gap=mi.Spacing.SM,
        ),
    )


def playground() -> mi.Node:
    """A bar of buttons that turns, and its separators with it."""
    line = mi.Separator(orientation=mi.Orientation.VERTICAL)
    bar = mi.Container(
        mi.Button("Back"),
        mi.Button("Forward"),
        line,
        mi.Button("Reload"),
        direction=mi.LayoutDirection.ROW,
        gap=mi.Spacing.SM,
        align_self=mi.Align.START,
    )
    vertical = mi.Switch("Buttons in a column")

    @vertical.toggled.connect
    def turn(on: bool) -> None:
        bar.direction = mi.LayoutDirection.COLUMN if on else mi.LayoutDirection.ROW
        line.orientation = mi.Orientation.HORIZONTAL if on else mi.Orientation.VERTICAL

    return section("Try it", vertical, bar)


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native separator."""
    return section(
        "A platform option",
        mi.Text("Plain"),
        mi.Separator(),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
