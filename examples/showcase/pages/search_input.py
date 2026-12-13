"""Search input: mitsuami's examples/search_input.rs.

- A list of fruit, filtered as the platform asks for searches: once
  typing pauses on AppKit, GTK and Qt, at once on WinUI, on Return, and
  when the field is cleared.
- Suggestions: as you type, fruit starting with it in a list under the
  field, each with its colour on a second line. The field keeps the
  keyboard: the arrows move through the list, Return or a click picks,
  Escape hides it.
- Open Quickly, as Xcode's: the fruit matching what's typed, listed
  beside the field. The field takes the arrows and Return before its
  own editing (`keys`): the arrows move through the list while typing
  goes on in the field, and Return opens the one marked.
- A playground: what's typed next to what was searched for, and how
  many searches came, with switches to search only on Return (and when
  cleared, for searches that take a while: `search_on_return`) and to
  turn the field off.
- A raw platform setting (a native tweak): when each platform searches
  is its own.
"""

from __future__ import annotations

import ctypes

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
    heading,
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of

FRUIT = [
    "Apple",
    "Apricot",
    "Banana",
    "Blackberry",
    "Cherry",
    "Grape",
    "Lemon",
    "Mango",
    "Orange",
    "Peach",
    "Pear",
    "Plum",
]


def find_fruit() -> mi.Node:
    found = mi.Text(", ".join(FRUIT))

    def search(query: str) -> None:
        matches = [f for f in FRUIT if query.lower() in f.lower()]
        found.text = ", ".join(matches) if matches else "No fruit matches"

    return section(
        "Find a fruit",
        mi.SearchInput(
            a11y_label="Fruit", placeholder="Search fruit", on_searched=search
        ),
        found,
    )


def colour(fruit: str) -> str:
    if fruit in ("Banana", "Lemon", "Mango"):
        return "Yellow"
    if fruit in ("Orange", "Apricot", "Peach"):
        return "Orange"
    if fruit in ("Blackberry", "Grape", "Plum"):
        return "Purple"
    if fruit == "Pear":
        return "Green"
    return "Red"


def suggest_fruit() -> mi.Node:
    """Fruit starting with what's typed, suggested under the field."""
    picked = mi.Text("Nothing picked yet.")
    field = mi.SearchInput(
        a11y_label="Suggested fruit", placeholder="Type a, b, p…", width=280
    )
    suggested: list[str] = []

    def suggest(text: str) -> None:
        typed = text.lower()
        suggested[:] = [f for f in FRUIT if typed and f.lower().startswith(typed)]
        field.set_suggestions([(f, colour(f)) for f in suggested])

    @field.suggestion_chosen.connect
    def choose(index: int) -> None:
        fruit = suggested[index]
        picked.text = f"Picked {fruit}."
        field.text = fruit
        suggest(fruit)

    field.text_changed.connect(suggest)
    return section("Suggestions", field, picked)


def open_quickly() -> mi.Node:
    """A field that moves through the list under it while it keeps the
    keyboard: its own keys come before its editing."""
    opened = mi.Text("Nothing opened yet.")
    field = mi.SearchInput(
        a11y_label="Open Quickly",
        placeholder="Open Quickly",
        width=280,
        keys=[
            mi.Shortcut(mi.Key.DOWN),
            mi.Shortcut(mi.Key.UP),
            mi.Shortcut(mi.Key.ENTER),
        ],
    )
    # Every fruit, shown while it matches, the marked one in bold.
    rows = {fruit: mi.Text(fruit) for fruit in FRUIT}
    marked = 0

    def matches() -> list[str]:
        typed = field.text.lower()
        return [f for f in FRUIT if typed in f.lower()]

    def show() -> None:
        found = matches()
        for fruit, row in rows.items():
            row.hidden = fruit not in found
            bold = marked < len(found) and found[marked] == fruit
            row.font_weight = mi.FontWeight.BOLD if bold else mi.FontWeight.REGULAR

    @field.text_changed.connect
    def typed(_: str) -> None:
        # Typing starts the marking over at the first match.
        nonlocal marked
        marked = 0
        show()

    @field.key_pressed.connect
    def key(shortcut: mi.Shortcut) -> None:
        nonlocal marked
        found = matches()
        if shortcut.key == mi.Key.DOWN:
            marked = min(marked + 1, max(len(found) - 1, 0))
        elif shortcut.key == mi.Key.UP:
            marked = max(marked - 1, 0)
        elif shortcut.key == mi.Key.ENTER and marked < len(found):
            opened.text = f"Opened {found[marked]}."
        show()

    show()
    return mi.Column(
        heading("Open Quickly"),
        mi.Row(
            field,
            mi.Column(*rows.values(), gap=mi.Spacing.XS),
            gap=mi.Spacing.XL,
            align_items=mi.Align.START,
        ),
        opened,
        gap=mi.Spacing.MD,
    )


def playground() -> mi.Node:
    """What the field holds, and what the platform asked to search for."""
    field = mi.SearchInput(a11y_label="Playground")
    status = caption('Typed ""; no search yet')
    searched: str | None = None
    searches = 0

    def update() -> None:
        if searched is None:
            status.text = f'Typed "{field.text}"; no search yet'
        else:
            status.text = (
                f'Typed "{field.text}"; searched for "{searched}" ({searches} searches)'
            )

    @field.searched.connect
    def search(query: str) -> None:
        nonlocal searched, searches
        searched = query
        searches += 1
        update()

    field.text_changed.connect(lambda _: update())
    on_return = mi.Switch("Search on Return")
    on_return.toggled.connect(lambda on: setattr(field, "search_on_return", on))
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(field, "enabled", on))
    return section(
        "Try it",
        mi.Grid(
            mi.Text("Search"),
            field,
            mi.Text("Search on Return"),
            on_return,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        status,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native field."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                lambda view: objc(view).setSendsSearchStringImmediately_(True),
                "AppKit: sendsSearchStringImmediately searches on every keystroke, "
                "without waiting for a pause.",
            ),
        ),
        gtk=Tweak(
            lambda entry: gtk("gtk_search_entry_set_search_delay", ctypes.c_uint)(
                entry, 1000
            ),
            "GTK: search-delay waits a second after typing stops before it "
            "searches, not 150 ms.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(delaySearch=True),
                "Kirigami: delaySearch waits 2 seconds after typing stops before it "
                "searches, for slow searches.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: Header draws a caption above the search box, WinUI's own way "
            "to label it."
        ),
    )
    count = caption("Searches: 0 plain, 0 tweaked")
    plain = 0
    tweaked_count = 0

    def show() -> None:
        count.text = f"Searches: {plain} plain, {tweaked_count} tweaked"

    def searched_plain(_: str) -> None:
        nonlocal plain
        plain += 1
        show()

    def searched_tweaked(_: str) -> None:
        nonlocal tweaked_count
        tweaked_count += 1
        show()

    return section(
        "A platform option",
        mi.SearchInput(
            a11y_label="Plain", placeholder="Plain", on_searched=searched_plain
        ),
        tweaked(
            mi.SearchInput(
                a11y_label="Tweaked",
                placeholder="Tweaked",
                on_searched=searched_tweaked,
            ),
            tweak,
        ),
        count,
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(
        find_fruit(), suggest_fruit(), open_quickly(), playground(), platform_option()
    )
