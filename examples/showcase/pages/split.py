"""Split: mitsuami's examples/split.rs.

A Git client's window: branches beside the history, and the history over
a commit's details, each split by the platform's divider.

- Drag a divider: the label under the branches follows it.
- The branches are at least 160 wide and the history 200: the divider
  stops there.
- "Reset" puts the sidebar back at 220, which isn't reported as a move.
- "Hide Branches" hides the sidebar: its pane collapses with the divider,
  and the history fills the window. Shown again, it comes back at the
  width it had.
- The branches are a sidebar pane (`sidebar_pane`): on Windows, under tabs
  in the title bar, it's on the layer WinUI puts navigation on. Elsewhere
  it's as it was.
- The history pane is a scroll view: dragged smaller than its content, it
  scrolls. A pane is cut at its divider on every platform; what doesn't
  fit scrolls only if the app puts it in a scroll view (or a list).
"""

from __future__ import annotations

import mitsuami as mi

SECONDARY = mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)


def page() -> mi.Node:
    wide = mi.Text("220 wide", text_color=SECONDARY)

    def show_width(width: float) -> None:
        wide.text = f"{width:.0f} wide"

    split = mi.Split(value=220, grow=1, on_number_changed=show_width)

    def reset() -> None:
        # Not reported as a move: the label follows here.
        split.value = 220
        show_width(220)

    branches = mi.Column(
        mi.Text(
            "LOCAL BRANCHES", text_style=mi.TextStyle.CAPTION, text_color=SECONDARY
        ),
        mi.Text("main"),
        mi.Text("feature/split"),
        wide,
        mi.Button("Reset", on_clicked=reset),
        sidebar_pane=True,
        padding=12,
        gap=6,
        min_width=160,
    )
    toggle = mi.Button("Hide Branches")

    @toggle.clicked.connect
    def hide_or_show() -> None:
        branches.hidden = not branches.hidden
        toggle.text = "Show Branches" if branches.hidden else "Hide Branches"

    history = mi.ScrollView(
        mi.Column(
            mi.Row(toggle),
            mi.Text("Add splits"),
            mi.Text("Colour buttons' and toggle buttons' icons"),
            mi.Text("Send every node's first frame"),
            padding=12,
            gap=6,
        ),
        min_height=80,
    )
    details = mi.Column(
        mi.Text("Commit 54b9153", text_color=SECONDARY), padding=12, min_height=80
    )
    split.add(
        branches,
        mi.Split(
            history,
            details,
            orientation=mi.Orientation.VERTICAL,
            value=260,
            min_width=200,
        ),
    )
    return split
