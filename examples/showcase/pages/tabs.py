"""Tabs: mitsuami's examples/tabs.rs.

A preferences window with its panes in the platform's tab view.

- Pick a tab with the pointer, or with the keyboard where the platform
  lets tabs take focus: the page follows.
- Type a name, pick another tab and come back: it's still there, as
  hidden pages stay built.
- "Next tab" picks from the app's side: the tabs follow.
- On GNOME and KDE, "Tabs" switches between the two ways they show tabs:
  navigation tabs (libadwaita's view switcher, Kirigami's navigation bar)
  and a tab bar (GTK's notebook, Qt's tab bar). The page shown stays.
- "Icons" puts an icon on each tab, where the platform's tabs show one:
  libadwaita's view switcher, WinUI's selector bar, Qt's tabs. AppKit's
  tab view and GTK's notebook show only titles.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import per_toolkit

PANES = ["General", "Appearance", "Advanced"]
STYLES = [mi.TabsStyle.NAVIGATION, mi.TabsStyle.TAB_BAR]


def pane(*children: mi.Node) -> mi.Column:
    return mi.Column(*children, padding=mi.Spacing.LG, gap=mi.Spacing.MD)


def preferences() -> mi.Node:
    # Only GNOME and KDE have two ways; the others show theirs.
    two_ways = per_toolkit(macos=False, gtk=True, kde=True, windows=False)
    icons = per_toolkit(
        macos=["gearshape", "paintbrush", "wrench.and.screwdriver"],
        gtk=[
            "emblem-system-symbolic",
            "applications-graphics-symbolic",
            "applications-engineering-symbolic",
        ],
        kde=["configure", "preferences-desktop-theme", "preferences-other"],
        windows=["", "", ""],
    )
    showing = mi.Text("Showing General")
    tabs = mi.Tabs(
        pane(
            mi.Text("Name"),
            mi.TextInput(placeholder="Untitled"),
            mi.Checkbox("Open at login"),
        ),
        pane(mi.Switch("Dark mode"), mi.Checkbox("Show the status bar")),
        pane(
            mi.Checkbox("Verbose logging"),
            mi.Text("Changes here take effect after a restart."),
        ),
        tab_titles=PANES,
        tab_icons=icons,
        selected=0,
        style=STYLES[0],
        grow=1,
        on_selection_changed=lambda i: setattr(showing, "text", f"Showing {PANES[i]}"),
    )

    def next_tab() -> None:
        tabs.selected = (tabs.selected + 1) % len(PANES)
        showing.text = f"Showing {PANES[tabs.selected]}"

    def show_icons(on: bool) -> None:
        tabs.tab_icons = icons if on else [""] * len(PANES)

    controls = mi.Row(
        mi.Button("Next tab", on_clicked=next_tab),
        showing,
        mi.Text("Icons"),
        mi.Switch("Icons", checked=True, on_toggled=show_icons),
        gap=mi.Spacing.MD,
        align_items=mi.Align.CENTER,
    )
    if two_ways:
        way = mi.Select(
            label="Tabs",
            options=["Navigation tabs", "Tab bar"],
            selected=0,
            on_selection_changed=lambda i: setattr(tabs, "style", STYLES[i]),
        )
        controls.add(
            mi.Row(mi.Text("Tabs"), way, gap=mi.Spacing.SM, align_items=mi.Align.CENTER)
        )
    return mi.Column(tabs, controls, padding=mi.Spacing.XL, gap=mi.Spacing.MD, grow=1)
