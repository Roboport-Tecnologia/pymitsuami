"""Popover: mitsuami's examples/popover.rs.

- Contains in: a button whose popover lists branches, under it, as the
  platform shows popovers (an `NSPopover` with its arrow on macOS, a
  popover on GNOME, a flyout on Windows, a popup on KDE). A click outside
  or Escape dismisses it, and the status says so.
- A form in one: Rename… opens a field with the branch's name, and its
  button renames it. Dismissing the popover (a click outside, Escape) drops
  what was typed, as a cancelled edit; the next opening starts from the
  name again.
- Close and Reopen, in the Rename popover: closes it, then opens it again
  a tenth of a second later, while it's still animating out (on macOS). It
  should close and come back.
"""

from __future__ import annotations

import mitsuami as mi


def page() -> mi.Node:
    name = "feature/popover"
    status = mi.Text(f"The branch is {name}.", test_id="status")

    branches = mi.Popover(
        mi.Text("Branches", text_style=mi.TextStyle.HEADLINE),
        mi.Text("main"),
        mi.Text("develop"),
        mi.Text("release/2026.22"),
        gap=mi.Spacing.SM,
    )
    # What's typed, applied only by the Rename button.
    draft = mi.TextInput(a11y_label="Name", width=240)

    def show_status() -> None:
        if branches.shown:
            status.text = "Branches open: click outside or press Escape."
        elif rename.shown:
            status.text = "Rename open: Escape cancels."
        else:
            status.text = f"The branch is {name}."

    def open_branches() -> None:
        branches.shown = True
        show_status()

    def open_rename() -> None:
        draft.text = name
        rename.shown = True
        show_status()

    def apply() -> None:
        nonlocal name
        name = draft.text
        rename.shown = False
        show_status()

    def close_and_reopen() -> None:
        rename.shown = False
        show_status()

        def reopen() -> None:
            if not rename.is_destroyed:
                rename.shown = True
                show_status()

        mi.after(0.1, reopen)

    rename = mi.Popover(
        draft,
        mi.Button("Rename", on_clicked=apply),
        mi.Button("Close and Reopen", on_clicked=close_and_reopen),
        gap=mi.Spacing.SM,
    )
    # The user dismissing one: `shown` follows, and so does the status.
    branches.shown_changed.connect(lambda _: show_status())
    rename.shown_changed.connect(lambda _: show_status())

    return mi.Column(
        mi.Row(mi.Button("Contains in", on_clicked=open_branches), branches),
        mi.Row(mi.Button("Rename…", on_clicked=open_rename), rename),
        status,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
        align_items=mi.Align.START,
    )
