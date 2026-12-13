"""Menu buttons: mitsuami's examples/menu_button.rs.

Click a button to open its menu, as the platform shows it (a pull-down on
macOS, a popover on GNOME, a flyout on Windows, a menu on KDE).

- A gallery: a caption, an icon before it, the icon alone, borderless, and
  disabled. Each platform draws its own arrow.
- A machine's actions: items that change with its state (Start or Stop, a
  disabled Reset while it's off), a submenu of radio items, a check item
  and separators. The log under it says what was chosen.
- A menu built as it opens (`build_menu`), as a Git client's Git-Flow
  menu: Finish names the branch chosen beside it when the menu opens, and
  isn't there on main. What it reads is read then, not followed, so the
  menu isn't built again while the branch changes.
- A raw platform setting (a native tweak).
"""

from __future__ import annotations

import ctypes

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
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
    menu = [
        mi.MenuItem("Disc image…"),
        mi.MenuItem("Folder…"),
        mi.SEPARATOR,
        mi.MenuItem("Guest tools"),
    ]
    return section(
        "Menu buttons",
        mi.Row(
            mi.MenuButton("Add", menu=menu),
            mi.MenuButton("Add", menu=menu, icon=plus()),
            mi.MenuButton("Add", menu=menu, icon=plus(), icon_only=True, tooltip="Add"),
            mi.MenuButton(
                "Add", menu=menu, icon=plus(), style=mi.ButtonStyle.BORDERLESS
            ),
            mi.MenuButton("Add", menu=menu, enabled=False),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
    )


SPEEDS = ["Slow", "Normal", "Fast"]


def machine() -> mi.Node:
    """A machine's actions, which follow its state."""
    running = False
    speed = "Normal"
    sound = True
    log = "Nothing chosen yet"
    state = mi.Text("Windows 98 is off", grow=1.0)
    status = caption("")
    actions = mi.MenuButton("Actions")

    def refresh() -> None:
        state.text = "Windows 98 is running" if running else "Windows 98 is off"
        status.text = f"{log} · speed {speed} · sound {'on' if sound else 'off'}"

    def start_stop() -> None:
        nonlocal running, log
        running = not running
        log = "Started" if running else "Stopped"
        refresh()

    def reset() -> None:
        nonlocal log
        log = "Reset"
        refresh()

    def set_speed(name: str) -> None:
        nonlocal speed
        speed = name
        refresh()

    def toggle_sound() -> None:
        nonlocal sound
        sound = not sound
        refresh()

    # Its items follow the machine's state, as Rust's reactive titles,
    # `enabled(signal)`, `.radio(...)` and `.bind(signal)` have them.
    actions.menu = [
        mi.MenuItem(lambda: "Stop" if running else "Start", start_stop),
        mi.MenuItem("Reset", reset, enabled=lambda: running),
        mi.SEPARATOR,
        mi.Submenu(
            "Speed",
            [
                mi.MenuItem(
                    name,
                    lambda name=name: set_speed(name),
                    radio=lambda name=name: name == speed,
                )
                for name in SPEEDS
            ],
        ),
        mi.MenuItem("Sound", toggle_sound, checked=lambda: sound),
    ]

    refresh()
    return section(
        "A machine",
        mi.Row(state, actions, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        status,
    )


BRANCHES = ["main", "feature/login", "release/2.0"]


def git_flow() -> mi.Node:
    """A menu that depends on the moment it opens: the branch chosen then."""
    log = caption("Nothing chosen yet")
    branch = mi.Select(label="Branch", options=BRANCHES, selected=0)

    def say(what: str) -> None:
        log.text = what

    def menu() -> list[mi.MenuEntry]:
        name = BRANCHES[branch.selected]
        entries: list[mi.MenuEntry] = [
            mi.MenuItem("Start Feature…", lambda: say("Started a feature"))
        ]
        if name != "main":
            entries.append(
                mi.MenuItem(f"Finish {name}", lambda: say(f"Finished {name}"))
            )
        return entries

    flow = mi.MenuButton("Git-Flow")
    flow.build_menu(menu, mi.MenuTarget.BUTTON_MENU)
    return section(
        "Built as it opens",
        mi.Row(branch, flow, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        log,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native button."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSControlSizeLarge.
                lambda view: objc(view).setControlSize_(3),
                "AppKit: a large control size, as prominent toolbar and sheet "
                "buttons use.",
            ),
        ),
        gtk=Tweak(
            # GTK_ARROW_UP.
            lambda button: gtk("gtk_menu_button_set_direction", ctypes.c_int)(
                button, 0
            ),
            "GTK: direction up opens the popover above the button, and turns its "
            "arrow.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(flat=True),
                "Qt Quick: flat draws the button without a frame until hovered.",
            ),
        ),
        windows=windows_tweak("WinUI: CornerRadius rounds the button into a pill."),
    )
    menu = [mi.MenuItem("Disc image…"), mi.MenuItem("Folder…")]
    return section(
        "A platform option",
        mi.Row(
            mi.MenuButton("Plain", menu=menu),
            tweaked(mi.MenuButton("Tweaked", menu=menu), tweak),
            gap=mi.Spacing.LG,
            align_items=mi.Align.CENTER,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), machine(), git_flow(), platform_option())
