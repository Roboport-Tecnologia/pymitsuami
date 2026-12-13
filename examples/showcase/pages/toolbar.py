"""Toolbar: mitsuami's examples/toolbar.rs.

2ksbox's launcher header: the window's title in the bar across the top,
and at its trailing end a download's progress (only while it runs) and a
status line cut off at one line.

- Start and stop the download: its item comes and goes.
- Make the status long: it's cut off, and its tooltip has all of it.
- The toolbar's button works like any other.
"""

from __future__ import annotations

import mitsuami as mi

LONG = (
    "Couldn't start the player: /Applications/2ksbox.app/Contents/MacOS/player "
    "exited with status 1 before its window opened."
)


def destroy_with(root: mi.Node, *nodes: mi.Node) -> None:
    """Destroys `nodes` when `root` goes, as nodes outside its tree."""

    @root.destroyed.connect
    def destroy() -> None:
        for node in nodes:
            node.destroy()


def toolbar(root: mi.Node, *items: mi.ToolbarItem) -> None:
    """Puts `items` in the toolbar of the window `root` is in, while `root`
    lives, as Rust's `<Toolbar>` does."""
    # `root` is built before it's put in its window: the items go there
    # when it is.

    @root.window_changed.connect
    def attach(window: mi.Node | None) -> None:
        if isinstance(window, mi.Window):
            window.add(*items)

    destroy_with(root, *items)


def launcher() -> mi.Node:
    busy = False
    machines = 0

    # Rust's <Show> empties the item while it's stopped, and an empty item
    # is hidden: here the item hides.
    download = mi.ToolbarItem(
        mi.Row(
            mi.Spinner(label="Downloading presets"),
            mi.Text("Downloading presets… 12 MB"),
            gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        hidden=True,
    )
    status = mi.Text("Ready", max_lines=1, max_width=320, tooltip="Ready")
    count = mi.Text("No machines yet.")

    def new_machine() -> None:
        nonlocal machines
        machines += 1
        count.text = "1 machine." if machines == 1 else f"{machines} machines."

    def set_status(text: str) -> None:
        status.text = text
        status.tooltip = text

    toggle = mi.Button("Start a download")

    @toggle.clicked.connect
    def start_or_stop() -> None:
        nonlocal busy
        busy = not busy
        download.hidden = not busy
        toggle.text = "Stop the download" if busy else "Start a download"

    root = mi.Column(
        count,
        mi.Row(
            toggle,
            mi.Button("Long status", on_clicked=lambda: set_status(LONG)),
            mi.Button("Short status", on_clicked=lambda: set_status("Ready")),
            gap=mi.Spacing.MD,
        ),
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
    )
    toolbar(
        root,
        download,
        mi.ToolbarItem(status),
        mi.ToolbarItem(mi.Button("New machine", on_clicked=new_machine)),
    )
    return root
