"""Measurements: mitsuami's examples/measurements.rs.

Resize the window and watch the layout adapt:

- A media query: the window's content size. Below 640 wide, the sidebar
  moves above the content.
- A container query: a node's size (`size_changed`). The panel's cards go
  in as many columns as the panel has room for, whatever the window's
  width, so they change when the sidebar moves too.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import caption, heading


def sidebar() -> mi.Container:
    """A column beside the content, or a row above it: `wide` sets which."""
    return mi.Container(
        *[mi.Button(name) for name in ("Inbox", "Drafts", "Sent", "Archive")],
        direction=mi.LayoutDirection.COLUMN,
        width=160,
        align_items=mi.Align.START,
        gap=mi.Spacing.SM,
        shrink=0,
    )


def card(index: int) -> mi.Column:
    return mi.Column(
        mi.Text(f"Card {index}"),
        mi.Progress(label="Progress", progress=index / 6),
        width=mi.Length.percent(100),
        padding=mi.Spacing.SM,
        gap=mi.Spacing.XS,
    )


def panel() -> mi.Column:
    cards = [card(i) for i in range(1, 7)]
    size = caption("")

    def measured(panel_size: mi.Size) -> None:
        width = panel_size.width
        columns = 3 if width >= 480 else 2 if width >= 300 else 1
        size.text = f"{width:.0f} wide: {columns} columns"
        for c in cards:
            c.width = mi.Length.percent(100 / columns)

    # No wider than the room left, whatever its cards' width.
    return mi.Column(
        heading("Panel"),
        size,
        mi.Row(*cards, wrap=True),
        grow=1,
        min_width=0,
        gap=mi.Spacing.SM,
        on_size_changed=measured,
    )


def content() -> mi.Node:
    viewport = caption("")
    side = sidebar()
    layout = mi.Container(
        side, panel(), direction=mi.LayoutDirection.ROW, gap=mi.Spacing.LG
    )
    root = mi.Column(viewport, layout, padding=mi.Spacing.XL, gap=mi.Spacing.LG)

    def resized(size: mi.Size) -> None:
        wide = size.width >= 640
        where = "sidebar beside" if wide else "sidebar above"
        # The multiplication sign, as Rust's example writes it.
        viewport.text = f"Window {size.width:.0f} × {size.height:.0f}: {where}"  # noqa: RUF001
        layout.direction = mi.LayoutDirection.ROW if wide else mi.LayoutDirection.COLUMN
        side.direction = mi.LayoutDirection.COLUMN if wide else mi.LayoutDirection.ROW
        side.width = 160 if wide else mi.Length.auto()

    window: mi.Window | None = None

    # Rust's use_viewport: the window the page is in, once it's laid out
    # in one (the showcase adds the page after building it).
    @root.size_changed.connect
    def attach(_: mi.Size) -> None:
        nonlocal window
        node = root.window
        if window is not None or not isinstance(node, mi.Window):
            return
        window = node
        window.resized.connect(resized)
        root.destroyed.connect(lambda: node.resized.disconnect(resized))
        resized(window.content_size)

    return root
