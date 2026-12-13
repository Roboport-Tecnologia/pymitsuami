"""Document tabs: mitsuami's examples/document_tabs.rs.

A notepad with a tab for each open note, and one text area that shows the
chosen note, as a terminal draws its sessions on one surface: the tabs
have no pages.

- Pick a tab: the area shows its note. Type in it, pick another and come
  back: the note kept what was typed.
- Close a tab with its close button (or a middle click, where the platform
  has one): a note with changes asks first, here by marking its tab, and
  goes on the second close.
- Drag a tab to another place: the notes' order follows.
- The new-tab button opens an empty note, and chooses it.
- "Tabs" picks where they show: the platform's place (the title bar on
  macOS, as Safari's and Xcode's, and on Windows; a strip on GNOME and
  KDE), a strip above the area everywhere, the window's (a strip on GNOME
  and KDE, which have none), or the title's row: on macOS beside the
  window's buttons with the title hidden, as Safari's compact tabs (the
  header bar's title on GNOME, the window's title bar on Windows, a strip
  on KDE).
- In a title bar, WinUI puts the tabs on Mica Alt, as File Explorer has
  them: tinted by the wallpaper more strongly than Mica.
- A raw platform setting, through `.native()`: on Windows, "Chosen tab in
  the content's colour" gives the chosen tab Mica's solid colour, as
  Terminal's takes its terminal's. Colours are each platform's own.
"""

from __future__ import annotations

from dataclasses import dataclass

import mitsuami as mi
from showcase.common import Tweak, caption, per_toolkit, windows_tweak

STYLES = [
    ("The platform's place", mi.DocumentTabsStyle.AUTOMATIC),
    ("A strip", mi.DocumentTabsStyle.STRIP),
    ("The window's", mi.DocumentTabsStyle.WINDOW),
    ("The title's row", mi.DocumentTabsStyle.TITLE_ROW),
]


@dataclass
class Note:
    id: int
    name: str
    text: str
    edited: bool = False  # Changed since it was opened.
    asked: bool = False  # Asked to close once with changes: the next close goes.

    def title(self) -> str:
        """Its tab's title: marked while it has changes, as editors mark
        them."""
        if self.asked:
            return f"{self.name} (close again to discard)"
        if self.edited:
            return f"• {self.name}"
        return self.name


def notepad() -> mi.Node:
    notes = [
        Note(1, "Groceries", "Milk\nEggs\nBread\n"),
        Note(2, "Ideas", "A notepad with tabs.\n"),
        Note(3, "Todo", "Write the docs.\n"),
    ]
    current = 1
    next_id = 4

    tabs = mi.DocumentTabs(closable=True, reorderable=True, new_tab_button=True)
    area = mi.TextArea(a11y_label="Note", grow=1)
    empty = mi.Text("No notes open: the new-tab button opens one.", hidden=True)

    def note() -> Note | None:
        return next((n for n in notes if n.id == current), None)

    def show() -> None:
        """The tabs and the area, as the notes are now."""
        tabs.tab_titles = [n.title() for n in notes]
        chosen = note()
        if chosen is not None:
            tabs.selected = notes.index(chosen)
            area.text = chosen.text
        area.hidden = not notes
        empty.hidden = bool(notes)

    @tabs.selection_changed.connect
    def choose(index: int) -> None:
        nonlocal current
        if 0 <= index < len(notes):
            current = notes[index].id
            show()

    @tabs.tab_close_requested.connect
    def close(index: int) -> None:
        nonlocal current
        closing = notes[index]
        if closing.edited and not closing.asked:
            closing.asked = True
        else:
            notes.remove(closing)
            if closing.id == current and notes:
                # The platform's choice isn't reported: the neighbour.
                current = notes[min(index, len(notes) - 1)].id
        show()

    @tabs.tab_moved.connect
    def reorder(old: int, new: int) -> None:
        notes.insert(min(new, len(notes) - 1), notes.pop(old))
        show()

    @tabs.new_tab_requested.connect
    def new_tab() -> None:
        nonlocal current, next_id
        notes.append(Note(next_id, f"Untitled {next_id - 3}", ""))
        current = next_id
        next_id += 1
        show()

    @area.text_changed.connect
    def typed(text: str) -> None:
        chosen = note()
        if chosen is not None and chosen.text != text:
            chosen.text = text
            chosen.edited = True
            chosen.asked = False
            if tabs.tab_titles[notes.index(chosen)] != chosen.title():
                tabs.tab_titles = [n.title() for n in notes]

    style = mi.Select(
        label="Tabs",
        options=[name for name, _ in STYLES],
        selected=0,
        on_selection_changed=lambda i: setattr(tabs, "style", STYLES[i][1]),
    )
    controls = mi.Row(
        mi.Text("Tabs"), style, gap=mi.Spacing.MD, align_items=mi.Align.CENTER
    )
    # Only WinUI's arm has a tweak: the others keep their colours.
    tweak = per_toolkit(
        macos=Tweak(None, ""),
        gtk=Tweak(None, ""),
        kde=Tweak(None, ""),
        # GAP: WinUI's arm merges theme resources into the TabView's
        # resources, and no Python binding wraps a WinUI element from its
        # pointer. Rust also makes the tabs again to take the tweak away,
        # since merged resources stay: here taking it away would need that.
        windows=windows_tweak(
            "WinUI: the chosen tab and the title bar in the window's background, "
            "as Terminal's tab takes its terminal's colour."
        ),
    )
    tweakable = per_toolkit(macos=False, gtk=False, kde=False, windows=True)
    about = caption(tweak.about)
    about.hidden = True
    if tweakable:

        def content_colour(on: bool) -> None:
            tabs.set_native_tweak(mi.toolkit(), tweak.run if on else None)
            about.hidden = not on

        label = "Chosen tab in the content's colour"
        controls.add(
            mi.Row(
                mi.Text(label),
                mi.Switch(label, on_toggled=content_colour),
                gap=mi.Spacing.SM,
                align_items=mi.Align.CENTER,
            )
        )
    show()
    # No gap after the tabs: where they're the window's, they take no room
    # here.
    return mi.Column(
        tabs,
        mi.Column(area, empty, controls, about, grow=1, gap=mi.Spacing.MD),
        grow=1,
    )
