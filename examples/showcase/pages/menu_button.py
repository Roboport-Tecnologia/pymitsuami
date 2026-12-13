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

from collections.abc import Sequence
from typing import Unpack

import mitsuami as mi
from showcase.common import caption, not_ported, per_toolkit, section
from showcase.common import page as page_of


def plus() -> str:
    return per_toolkit(
        macos="plus", gtk="list-add-symbolic", kde="list-add", windows=""
    )


def menu_button(
    text: str, menu: Sequence[mi.MenuEntry], /, **options: Unpack[mi.MenuButtonOptions]
) -> mi.MenuButton:
    """A menu button with its menu."""
    # GAP: a menu button's menu isn't a constructor keyword (Rust's `menu=`):
    # it's set by a call after.
    button = mi.MenuButton(text, **options)
    button.set_menu(menu, mi.MenuTarget.BUTTON_MENU)
    return button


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
            menu_button("Add", menu),
            menu_button("Add", menu, icon=plus()),
            menu_button("Add", menu, icon=plus(), icon_only=True, tooltip="Add"),
            menu_button("Add", menu, icon=plus(), style=mi.ButtonStyle.BORDERLESS),
            menu_button("Add", menu, enabled=False),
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

    # GAP: menu items don't follow state (Rust's reactive titles, `enabled(
    # signal)`, `.radio((signal, value))` and `.bind(signal)`): the menu is
    # set again after each change, and each check item's action flips it.
    def refresh() -> None:
        state.text = "Windows 98 is running" if running else "Windows 98 is off"
        status.text = f"{log} · speed {speed} · sound {'on' if sound else 'off'}"
        actions.set_menu(
            [
                mi.MenuItem("Stop" if running else "Start", start_stop),
                mi.MenuItem("Reset", reset, disabled=not running),
                mi.SEPARATOR,
                mi.Submenu(
                    "Speed",
                    [
                        mi.MenuItem(
                            name,
                            lambda name=name: set_speed(name),
                            check=mi.MenuCheck.RADIO_ON
                            if name == speed
                            else mi.MenuCheck.RADIO_OFF,
                        )
                        for name in SPEEDS
                    ],
                ),
                mi.MenuItem(
                    "Sound",
                    toggle_sound,
                    check=mi.MenuCheck.CHECKBOX_ON
                    if sound
                    else mi.MenuCheck.CHECKBOX_OFF,
                ),
            ],
            mi.MenuTarget.BUTTON_MENU,
        )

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
    menu = [mi.MenuItem("Disc image…"), mi.MenuItem("Folder…")]
    return section(
        "A platform option",
        mi.Row(
            menu_button("Plain", menu), gap=mi.Spacing.LG, align_items=mi.Align.CENTER
        ),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), machine(), git_flow(), platform_option())
