"""Group: mitsuami's examples/group.rs.

A machine's settings in groups, as each platform groups settings: a box
with its heading inside on macOS and KDE, a card under a heading on GNOME
and Windows.

- "Show headings" takes the headings away: the boxes stay, and their
  content moves up into the room the heading had.
- The CD drive's group has padding of the app's, on top of the platform's
  margins.
- A raw platform setting, through `.native()`, on the last group.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import not_ported

SECONDARY = mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)


def settings() -> mi.Node:
    cd_drive = mi.Group(
        mi.Row(
            mi.Column(
                mi.Text("Total Annihilation (1997)", text_style=mi.TextStyle.HEADLINE),
                mi.Text("ISO image", text_color=SECONDARY),
                grow=1,
            ),
            mi.Button("Eject"),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        padding=mi.Spacing.SM,
        title="CD drive",
    )
    memory = mi.NumberInput(label="Memory")
    # The range first: it clamps the value.
    memory.set_range(16, 512, 16)
    memory.value = 64
    machine = mi.Group(
        mi.Row(
            mi.Text("Memory (MB)", grow=1),
            memory,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.Checkbox("Start with sound"),
        mi.Checkbox("Pause in the background"),
        gap=mi.Spacing.SM,
        title="Machine",
    )
    platform = mi.Group(
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
        title="A platform option",
    )
    groups = [
        (cd_drive, "CD drive"),
        (machine, "Machine"),
        (platform, "A platform option"),
    ]

    def show_headings(on: bool) -> None:
        for group, title in groups:
            group.title = title if on else ""

    return mi.Column(
        mi.Switch("Show headings", checked=True, on_toggled=show_headings),
        cd_drive,
        machine,
        platform,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
    )
