"""Hover: mitsuami's examples/hover.rs.

Move the pointer over things here: each says when the platform reports
it over them.

- A box that stays hovered while the pointer is on the button inside.
- A list whose rows show their Start button while hovered, as 2ksbox's
  machines do; their context menu has Start too, for the keyboard.
- A label that turns into a field when double-clicked, as a name is
  renamed in place (the button beside it keeps its own clicks).
- A hint laid over a text area's first line, in the placeholder colour:
  it lets the pointer through, so a click on it reaches the text area.
  Turn "Clicks pass through" off and the hint takes the click instead,
  as anything laid over a control does.
"""

from __future__ import annotations

from dataclasses import dataclass

import mitsuami as mi
from showcase.common import page as page_of
from showcase.common import section


def over(hovered: bool) -> str:
    return "Hovered" if hovered else "Not hovered"


def a_box() -> mi.Node:
    state = mi.Text(over(False))
    return section(
        "A box and a button inside",
        mi.Row(
            state,
            mi.Button("Inside"),
            gap=mi.Spacing.MD,
            padding=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
            on_hover_changed=lambda o: setattr(state, "text", over(o)),
        ),
    )


@dataclass(frozen=True)
class Machine:
    id: int
    name: str


def rows() -> mi.Node:
    machines = [
        Machine(1, "Windows 98"),
        Machine(2, "Windows XP"),
        Machine(3, "Windows 2000"),
    ]
    started = mi.Text("Nothing started")

    def start(name: str) -> None:
        started.text = f"Started {name}"

    def row(m: Machine) -> mi.Node:
        button = mi.Button("Start", hidden=True, on_clicked=lambda: start(m.name))
        node = mi.Row(
            mi.Text(m.name, grow=1),
            button,
            gap=mi.Spacing.MD,
            padding=mi.Edges.symmetric(0, mi.Spacing.SM),
            height=32,
            align_items=mi.Align.CENTER,
            # Each row shows its own button while the pointer is on it.
            on_hover_changed=lambda o: setattr(button, "hidden", not o),
        )
        node.set_menu([mi.MenuItem("Start", lambda: start(m.name))])
        return node

    return section(
        "Rows",
        mi.ListView(machines, build=row, key=lambda m: m.id, height=120, width=320),
        started,
    )


def rename() -> mi.Node:
    name = "Windows 98"
    label = mi.Text(name)
    field = mi.TextInput(name, a11y_label="Name", hidden=True)

    @field.text_changed.connect
    def typed(text: str) -> None:
        nonlocal name
        name = text

    @field.submitted.connect
    def done() -> None:
        label.text = name
        field.hidden = True
        label.hidden = False

    def edit() -> None:
        field.text = name
        label.hidden = True
        field.hidden = False

    return section(
        "Double-click to rename",
        mi.Row(
            label,
            field,
            mi.Button("Inside"),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
            on_double_clicked=edit,
        ),
    )


def first_line_hint() -> mi.Column:
    """The hint, where the text area's first line starts on this platform."""
    insets = mi.text_area_insets()
    top, start = insets.top, insets.start
    return mi.Column(
        mi.Text(
            "Write a message",
            text_color=mi.Color.of_semantic(mi.SemanticColor.PLACEHOLDER),
        ),
        position=mi.Position.ABSOLUTE,
        inset=mi.Edges(
            mi.Length.points(top),
            mi.Length.auto(),
            mi.Length.auto(),
            mi.Length.points(start),
        ),
        click_through=True,
    )


def hint() -> mi.Node:
    """A hint over a text area, as an app lays one where the platform's text
    area shows no placeholder."""
    area = mi.TextArea(a11y_label="Message", grow=1)
    over_it = first_line_hint()
    area.text_changed.connect(lambda text: setattr(over_it, "hidden", text != ""))
    through = mi.Switch("Clicks pass through", checked=True)
    through.toggled.connect(lambda on: setattr(over_it, "click_through", on))
    return section(
        "A hint over a text area",
        mi.Column(area, over_it, width=320, height=100),
        mi.Row(
            mi.Text("Clicks pass through"),
            through,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
    )


def page() -> mi.Node:
    return page_of(a_box(), rows(), rename(), hint())
