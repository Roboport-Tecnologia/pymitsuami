"""Scroll view: mitsuami's examples/scroll_view.rs.

- Scroll views along each axis: a vertical list of rows, a horizontal
  strip, and a grid that scrolls both ways.
- A playground: hide the scroll bars (it still scrolls), and watch the
  offset as it scrolls.
- A raw platform setting, through `.native()`. Scroll bars are the one
  option every platform shares: the rest is each one's own.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import caption, not_ported, section
from showcase.common import page as page_of


def rows(count: int) -> list[mi.Node]:
    return [mi.Text(f"Row {i}") for i in range(1, count + 1)]


def tile(label: str) -> mi.Node:
    """A tile for the horizontal and two-way scroll views."""
    return mi.Column(
        mi.Text(label),
        width=72,
        height=48,
        justify_content=mi.Justify.CENTER,
        align_items=mi.Align.CENTER,
    )


def gallery() -> mi.Node:
    strip = [tile(f"{i}") for i in range(1, 13)]
    grid = [tile(f"{i // 8 + 1},{i % 8 + 1}") for i in range(48)]
    return section(
        "Axes",
        mi.Row(
            mi.Column(
                caption("Vertical"),
                mi.ScrollView(
                    mi.Column(*rows(20), gap=mi.Spacing.XS), width=160, height=120
                ),
                gap=mi.Spacing.SM,
            ),
            # Without a minimum width of 0, the column is as wide as the
            # widest content in it (as in CSS), and the scroll views in it
            # with it: they'd have nothing to scroll.
            mi.Column(
                caption("Horizontal"),
                mi.ScrollView(
                    mi.Row(*strip, gap=mi.Spacing.SM),
                    axes=mi.ScrollAxes.HORIZONTAL,
                    height=56,
                ),
                caption("Both"),
                mi.ScrollView(
                    mi.Grid(*grid, columns=[72] * 8, gap=mi.Spacing.SM),
                    axes=mi.ScrollAxes.BOTH,
                    height=120,
                ),
                gap=mi.Spacing.SM,
                grow=1,
                min_width=0,
            ),
            gap=mi.Spacing.LG,
            align_items=mi.Align.START,
        ),
    )


def playground() -> mi.Node:
    """One scroll view, its scroll bars to turn off, and its offset."""
    offset = caption("Scrolled to 0")
    view = mi.ScrollView(
        mi.Column(*rows(40), gap=mi.Spacing.XS),
        height=120,
        on_scrolled=lambda p: setattr(offset, "text", f"Scrolled to {p.y:.0f}"),
    )
    bars = mi.Switch(
        "Scroll bars",
        checked=True,
        on_toggled=lambda on: setattr(view, "scroll_bars", on),
    )
    return section(
        "Try it",
        mi.Row(
            mi.Text("Scroll bars"),
            bars,
            offset,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        view,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native scroll
    view."""
    return section(
        "A platform option",
        mi.Row(
            mi.ScrollView(
                mi.Column(*rows(20), gap=mi.Spacing.XS), width=160, height=120
            ),
            mi.ScrollView(
                mi.Column(*rows(20), gap=mi.Spacing.XS), width=160, height=120
            ),
            gap=mi.Spacing.LG,
        ),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
