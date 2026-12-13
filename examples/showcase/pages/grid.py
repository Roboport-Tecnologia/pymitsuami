"""Grid: mitsuami's examples/grid.rs.

- A form: labels in a column as wide as the widest, fields taking the
  rest, each pair on its own row.
- Cells placed by line and span: a heading across the whole grid, a tile
  two rows tall, a tile placed from the end.
- A playground: widen a tile across one to three columns, and the others
  flow around it.

A grid is the core's layout, not a native control: it looks and lays out
the same on every platform, and has no platform option.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import page as page_of
from showcase.common import section


def form() -> mi.Node:
    """Labels and fields: the first column as wide as its widest label, the
    second the rest."""

    def label(text: str) -> mi.Text:
        return mi.Text(text, align_self=mi.Align.CENTER)

    return section(
        "A form",
        mi.Grid(
            label("Name"),
            mi.TextInput(a11y_label="Name"),
            label("Email address"),
            mi.TextInput(a11y_label="Email address"),
            label("Role"),
            mi.Select(label="Role", options=["Reader", "Editor", "Owner"]),
            columns=[mi.Track.max_content(), mi.Track.fr()],
            gap=mi.Spacing.SM,
        ),
    )


def tile(text: str) -> mi.Group:
    """A tile, the platform's own card, named for where it goes."""
    return mi.Group(mi.Text(text))


def placed() -> mi.Node:
    """Cells placed by line and span: lines count from 1, and from the end
    when negative; a span is how many tracks a cell takes."""
    across = tile("Across all three columns")
    across.grid_column = mi.GridPlacement(span=3)
    tall = tile("Two rows tall")
    tall.grid_row = mi.GridPlacement(span=2)
    last = tile("In the last column")
    last.grid_column = mi.GridPlacement(-2)
    return section(
        "Placed by line and span",
        mi.Grid(
            across,
            tall,
            tile("Next in the flow"),
            last,
            tile("Under it, in the flow"),
            columns=[mi.Track.fr()] * 3,
            rows=[mi.Track.max_content(), 60, 60],
            gap=mi.Spacing.SM,
        ),
    )


def playground() -> mi.Node:
    """A tile widened across one to three columns, the others flowing
    around it."""
    widened = tile("Widened")
    span = mi.Slider(label="Columns the first tile takes")
    span.set_range(1, 3, 1)
    span.value = 1

    @span.number_changed.connect
    def widen(value: float) -> None:
        widened.grid_column = mi.GridPlacement(span=round(value))

    return section(
        "Try it",
        span,
        mi.Grid(
            widened,
            tile("Two"),
            tile("Three"),
            tile("Four"),
            tile("Five"),
            columns=[mi.Track.fr()] * 3,
            gap=mi.Spacing.SM,
        ),
    )


def page() -> mi.Node:
    return page_of(form(), placed(), playground())
