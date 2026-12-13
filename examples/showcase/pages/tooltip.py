"""Tooltips: mitsuami's examples/tooltip.rs.

Rest the pointer on anything here: each shows its tooltip as the
platform shows them (its delay, placement and look).

- A status line cut off at one line, whose tooltip has the whole text.
- Tooltips on controls, an image and a whole box.
- A tooltip that changes, and one that goes away.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import page as page_of
from showcase.common import section

STATUS = (
    "Couldn't start the player: /Applications/2ksbox.app/Contents/MacOS/player "
    "exited with status 1 before its window opened."
)


def status() -> mi.Node:
    return section(
        "A long status",
        # Cut off at one line; the whole of it is in the tooltip.
        mi.Text(STATUS, max_lines=1, tooltip=STATUS, width=320),
    )


def controls() -> mi.Node:
    memory = mi.NumberInput(label="Memory", tooltip="Memory in MB")
    memory.set_range(16, 512, 16)
    memory.value = 64
    blue = mi.Image(label="A blue square", tooltip="An image")
    blue.set_pixels(2, 2, bytes((40, 90, 200, 255)) * 4, 0.1)
    return section(
        "On controls",
        mi.Row(
            mi.Button("Play", tooltip="Starts the machine"),
            mi.Checkbox("Sound", tooltip="Emulates a Sound Blaster 16"),
            memory,
            blue,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.Column(
            mi.Text("A box"),
            mi.Text("with two lines"),
            padding=mi.Spacing.MD,
            gap=mi.Spacing.XS,
            tooltip="The whole box has a tooltip, where its children have none",
        ),
    )


def changing() -> mi.Node:
    play = mi.Button("Play", tooltip="Starts the machine")
    running = False

    @play.clicked.connect
    def toggle() -> None:
        nonlocal running
        running = not running
        play.text = "Stop" if running else "Play"
        play.tooltip = "Stops the machine" if running else "Starts the machine"

    hover = mi.Text("Hover me", tooltip="Here I am")
    shown = mi.Switch("Tooltip", checked=True)
    shown.toggled.connect(
        lambda on: setattr(hover, "tooltip", "Here I am" if on else "")
    )
    return section(
        "Changing",
        mi.Row(play, shown, hover, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def page() -> mi.Node:
    return page_of(status(), controls(), changing())
