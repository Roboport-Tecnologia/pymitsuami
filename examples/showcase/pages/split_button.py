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

import ctypes

import mitsuami as mi
from showcase.common import (
    Tweak,
    adw,
    caption,
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of


def plus() -> str:
    return per_toolkit(
        macos="plus", gtk="list-add-symbolic", kde="list-add", windows=""
    )


def gallery() -> mi.Node:
    menu = [mi.MenuItem("Folder…"), mi.MenuItem("Disc image…")]
    return section(
        "Split buttons",
        mi.Row(
            mi.SplitButton("Add", menu=menu),
            mi.SplitButton("Add", menu=menu, icon=plus()),
            mi.SplitButton(
                "Add", menu=menu, icon=plus(), icon_only=True, tooltip="Add"
            ),
            mi.SplitButton(
                "Add", menu=menu, icon=plus(), style=mi.ButtonStyle.BORDERLESS
            ),
            mi.SplitButton("Add", menu=menu, enabled=False),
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

    def refresh() -> None:
        done = at >= len(COMMITS)
        where.text = (
            "The rebase is done"
            if done
            else f"Rebasing: commit {at + 1} of {len(COMMITS)}, “{COMMITS[at]}”"
        )
        message.enabled = not done
        go_on.enabled = not done

    # Commit to Edit follows the message, as Rust's `menu_with=` has it.
    go_on.menu = [
        mi.MenuItem(
            "Commit to Edit",
            lambda: commit(),
            enabled=lambda: bool(message.text.strip()),
        ),
        mi.MenuItem("Skip", lambda: advance(f"Skipped “{COMMITS[at]}”")),
        mi.SEPARATOR,
        mi.MenuItem("Abort", lambda: abort()),
    ]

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
    refresh()
    return section(
        "A rebase",
        where,
        mi.Row(message, go_on, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        log,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native button."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                unified,
                "AppKit: the unified style, one segment whose menu opens when "
                "it's held down.",
            ),
        ),
        gtk=Tweak(
            # GTK_ARROW_UP.
            lambda widget: adw("adw_split_button_set_direction", ctypes.c_int)(
                widget, 0
            ),
            "GTK: direction up opens the popover above the button, and turns its "
            "arrow.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(flat=True),
                "Qt Quick: flat draws the buttons without a frame until hovered.",
            ),
        ),
        windows=windows_tweak("WinUI: CornerRadius rounds the button into a pill."),
    )
    menu = [mi.MenuItem("Folder…"), mi.MenuItem("Disc image…")]
    tweaked_menu = [mi.MenuItem("Folder…"), mi.MenuItem("Disc image…")]
    return section(
        "A platform option",
        mi.Row(
            mi.SplitButton("Plain", menu=menu),
            tweaked(mi.SplitButton("Tweaked", menu=tweaked_menu), tweak),
            gap=mi.Spacing.LG,
            align_items=mi.Align.CENTER,
        ),
        caption(tweak.about),
    )


def unified(view: int) -> None:
    """AppKit: the unified style, on an NSComboButton (macOS 13 and later)."""
    # Optional: only macOS needs it, and `needs` checks first.
    import objc as pyobjc  # ty: ignore[import-not-found]

    try:
        combo = pyobjc.lookUpClass("NSComboButton")
    except pyobjc.nosuchclass_error:
        return
    control = objc(view)
    if control.isKindOfClass_(combo):
        # NSComboButtonStyleUnified.
        control.setStyle_(1)


def page() -> mi.Node:
    return page_of(gallery(), rebase(), platform_option())
