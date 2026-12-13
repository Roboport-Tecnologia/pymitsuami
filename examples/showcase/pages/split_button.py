"""Split buttons: mitsuami's examples/split_button.rs.

Click a button for its own action, or its arrow for a menu of others, as
the platform shows them (a combo button on macOS, a split button on GNOME
and Windows, a button with an arrow button joined to it on KDE).

- A gallery: a caption, an icon before it, the icon alone, borderless, and
  disabled. Each platform draws its own arrow.
- A rebase stopped at a commit: Continue applies the next one; its menu
  commits the message typed as the commit to edit (only once there's one),
  skips the commit, or aborts. The log under it says what happened.
- A raw platform setting (a native tweak).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Unpack

import mitsuami as mi
from showcase.common import caption, not_ported, per_toolkit, section
from showcase.common import page as page_of


def plus() -> str:
    return per_toolkit(
        macos="plus", gtk="list-add-symbolic", kde="list-add", windows=""
    )


def split_button(
    text: str, menu: Sequence[mi.MenuEntry], /, **options: Unpack[mi.SplitButtonOptions]
) -> mi.SplitButton:
    """A split button with its menu."""
    # GAP: a split button's menu isn't a constructor keyword (Rust's
    # `menu=`): it's set by a call after.
    button = mi.SplitButton(text, **options)
    button.set_menu(menu, mi.MenuTarget.BUTTON_MENU)
    return button


def gallery() -> mi.Node:
    menu = [mi.MenuItem("Folder…"), mi.MenuItem("Disc image…")]
    return section(
        "Split buttons",
        mi.Row(
            split_button("Add", menu),
            split_button("Add", menu, icon=plus()),
            split_button("Add", menu, icon=plus(), icon_only=True, tooltip="Add"),
            split_button("Add", menu, icon=plus(), style=mi.ButtonStyle.BORDERLESS),
            split_button("Add", menu, enabled=False),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
    )


# The commits the rebase applies, in order.
COMMITS = ["Add the parser", "Fix a typo", "Speed up the lexer", "Update the docs"]


def rebase() -> mi.Node:
    """A rebase stopped at a commit, as a Git client shows one."""
    at = 1  # The commit it stopped at; past the end, it's done.
    where = mi.Text("")
    log = caption("Stopped at “Fix a typo”")
    message = mi.TextInput(grow=1.0, placeholder="A new message for this commit")
    go_on = mi.SplitButton("Continue")

    # GAP: the menu doesn't follow state (Rust's `menu_with=`, a menu that
    # changes with the message): it's set again after each change.
    def refresh() -> None:
        done = at >= len(COMMITS)
        where.text = (
            "The rebase is done"
            if done
            else f"Rebasing: commit {at + 1} of {len(COMMITS)}, “{COMMITS[at]}”"
        )
        message.enabled = not done
        go_on.enabled = not done
        go_on.set_menu(
            [
                mi.MenuItem(
                    "Commit to Edit", commit, disabled=not message.text.strip()
                ),
                mi.MenuItem("Skip", lambda: advance(f"Skipped “{COMMITS[at]}”")),
                mi.SEPARATOR,
                mi.MenuItem("Abort", abort),
            ],
            mi.MenuTarget.BUTTON_MENU,
        )

    def advance(what: str) -> None:
        nonlocal at
        log.text = what
        at += 1
        refresh()

    def commit() -> None:
        what = f"Committed “{message.text.strip()}”"
        message.text = ""
        advance(what)

    def abort() -> None:
        nonlocal at
        at = 1
        message.text = ""
        log.text = "Aborted, and started again at “Fix a typo”"
        refresh()

    go_on.clicked.connect(lambda: advance(f"Applied “{COMMITS[at]}”"))
    message.text_changed.connect(lambda _: refresh())
    refresh()
    return section(
        "A rebase",
        where,
        mi.Row(message, go_on, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        log,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native button."""
    menu = [mi.MenuItem("Folder…"), mi.MenuItem("Disc image…")]
    return section(
        "A platform option",
        mi.Row(
            split_button("Plain", menu), gap=mi.Spacing.LG, align_items=mi.Align.CENTER
        ),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), rebase(), platform_option())
