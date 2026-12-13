"""Select: mitsuami's examples/select.rs.

- A few selects: the first option chosen, another chosen, disabled, and one
  with a long option (AppKit sizes pop-ups for their widest option, the
  others for the chosen one).
- A playground: edit the options, choose one, turn it off.
- A raw platform setting (a native tweak). Selects have no semantic options
  past their options and choice: what platforms offer is each one's own.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import caption, not_ported, section
from showcase.common import page as page_of

SIZES = ["Small", "Medium", "Large"]


def labelled(text: str, select: mi.Select) -> tuple[mi.Text, mi.Row]:
    """A select beside its caption: selects draw none, so the label is only
    the accessible name."""
    return mi.Text(text), mi.Row(select)


def gallery() -> mi.Node:
    return section(
        "Selects",
        mi.Grid(
            *labelled("First option", mi.Select(label="First option", options=SIZES)),
            *labelled("Chosen", mi.Select(label="Chosen", options=SIZES, selected=2)),
            *labelled(
                "Disabled",
                mi.Select(label="Disabled", options=SIZES, selected=1, enabled=False),
            ),
            *labelled(
                "A long option",
                mi.Select(
                    label="A long option",
                    options=["Short", "A much, much longer option"],
                ),
            ),
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
    )


def options_of(text: str) -> list[str]:
    return [o.strip() for o in text.split(",") if o.strip()]


def playground() -> mi.Node:
    """One select, and its properties to change."""
    first = "Red, Green, Blue"
    color = mi.Select(label="Color", options=options_of(first), selected=0)
    chosen = caption("")

    def show() -> None:
        options = color.options
        index = color.selected
        if 0 <= index < len(options):
            chosen.text = f"Chosen: {options[index]} (option {index + 1})"
        else:
            chosen.text = "No options"

    text = mi.TextInput(first, a11y_label="Options", placeholder="Comma-separated")

    @text.text_changed.connect
    def edit(value: str) -> None:
        # Rust keeps its chosen index as the options change, past the end
        # too. Here it's set again, within the options there are.
        index = color.selected
        options = options_of(value)
        color.options = options
        if options:
            color.selected = min(max(index, 0), len(options) - 1)
        show()

    color.selection_changed.connect(lambda _: show())
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(color, "enabled", on))
    show()

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Options"),
            text,
            mi.Text("Enabled"),
            enabled,
            mi.Text("Color"),
            mi.Row(color),
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        chosen,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native select."""
    return section(
        "A platform option",
        mi.Row(
            mi.Select(label="Plain", options=SIZES, selected=1),
            gap=mi.Spacing.LG,
            align_items=mi.Align.CENTER,
        ),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
