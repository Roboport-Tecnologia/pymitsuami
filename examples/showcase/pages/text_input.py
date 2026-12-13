"""Text input: mitsuami's examples/text_input.rs.

- A few fields: empty with a placeholder, with text, read-only,
  disabled, and one with more text than fits.
- Checked fields: an email address and a port, each with an error
  while what's typed isn't one, the message under it. GTK marks the
  field red; elsewhere the message is the mark, and assistive
  technology reads the field as invalid everywhere.
- A playground: type, change the placeholder, say what it's for, make
  it read-only or turn it off, press Return to submit.
- A raw platform setting (a native tweak). Read-only and what it's for
  are the options every platform's text field has: the rest is each
  one's own.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable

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

# What a field can be for: the purposes every platform has, which pick an
# on-screen keyboard (GTK, WinUI, Qt) or autofill (AppKit).
PURPOSES = [
    ("Text", mi.InputPurpose.TEXT),
    ("Email", mi.InputPurpose.EMAIL),
    ("URL", mi.InputPurpose.URL),
    ("Phone", mi.InputPurpose.PHONE),
]


def form_grid(*cells: mi.Node) -> mi.Grid:
    return mi.Grid(
        *cells,
        columns=[mi.Track.max_content(), mi.Track.fr()],
        column_gap=mi.Spacing.MD,
        row_gap=mi.Spacing.SM,
        align_items=mi.Align.CENTER,
    )


def gallery() -> mi.Node:
    return section(
        "Fields",
        form_grid(
            mi.Text("Empty"),
            mi.TextInput(a11y_label="Empty", placeholder="A placeholder"),
            mi.Text("With text"),
            mi.TextInput("Ada Lovelace", a11y_label="With text"),
            # Selectable and copyable, and read as usual.
            mi.Text("Read-only"),
            mi.TextInput("ABCD-1234-EFGH", a11y_label="Read-only", read_only=True),
            mi.Text("Disabled"),
            mi.TextInput("Can't edit this", a11y_label="Disabled", enabled=False),
            # Scrolls as the platform scrolls it.
            mi.Text("Long"),
            mi.TextInput(
                "A line of text much longer than the field is wide, to scroll through",
                a11y_label="Long",
            ),
        ),
    )


def email_error(text: str) -> str | None:
    """What's wrong with an email address, if anything: an empty field isn't
    wrong yet."""
    user, at, host = text.partition("@")
    valid = bool(at) and user != "" and "." in host
    if text and not valid:
        return "An email address has a name, an @ and a domain"
    return None


def port_error(text: str) -> str | None:
    valid = text.isascii() and text.isdigit() and 0 < int(text) <= 65535
    if text and not valid:
        return "A port is a number from 1 to 65535"
    return None


def checked_field(
    field: mi.TextInput, error_of: Callable[[str], str | None], cells: list[mi.Node]
) -> None:
    """The field, then the message under it while there's one."""
    blank = mi.Text()
    message = mi.Text(text_style=mi.TextStyle.CAPTION)

    def check(text: str) -> None:
        error = error_of(text)
        field.error = error or ""
        message.text = error or ""
        blank.hidden = error is None
        message.hidden = error is None

    field.text_changed.connect(check)
    check(field.text)
    cells += [field, blank, message]


def checked() -> mi.Node:
    """Fields that say what's wrong with what's typed."""
    cells: list[mi.Node] = [mi.Text("Email")]
    checked_field(
        mi.TextInput(
            a11y_label="Email",
            placeholder="name@example.com",
            purpose=mi.InputPurpose.EMAIL,
        ),
        email_error,
        cells,
    )
    cells.append(mi.Text("Port"))
    checked_field(mi.TextInput("8080x", a11y_label="Port"), port_error, cells)
    return section("Checked", form_grid(*cells))


def playground() -> mi.Node:
    """One field, and its props to change."""
    name = mi.TextInput(a11y_label="Name", placeholder="Your name")
    status = caption("")
    submitted: str | None = None

    def update() -> None:
        typed = f"{len(name.text)} characters"
        if submitted is None:
            status.text = f"{typed}; press Return to submit"
        else:
            status.text = f'{typed}; submitted "{submitted}"'

    @name.submitted.connect
    def submit() -> None:
        nonlocal submitted
        submitted = name.text
        update()

    name.text_changed.connect(lambda _: update())
    update()

    placeholder = mi.TextInput("Your name", a11y_label="Placeholder")
    placeholder.text_changed.connect(lambda text: setattr(name, "placeholder", text))
    purpose = mi.Select(label="For", options=[n for n, _ in PURPOSES], selected=0)
    purpose.selection_changed.connect(
        lambda i: setattr(name, "purpose", PURPOSES[i][1])
    )
    read_only = mi.Switch("Read-only")
    read_only.toggled.connect(lambda on: setattr(name, "read_only", on))
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(name, "enabled", on))

    return section(
        "Try it",
        form_grid(
            mi.Text("Placeholder"),
            placeholder,
            mi.Text("For"),
            mi.Row(purpose),
            mi.Text("Read-only"),
            read_only,
            mi.Text("Enabled"),
            enabled,
            mi.Text("Name"),
            name,
        ),
        status,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native field."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                lambda view: objc(view).setBezeled_(False),
                "AppKit: bezeled off draws the field without its border, as "
                "fields edited in place are.",
            ),
        ),
        gtk=Tweak(
            # A GtkEntry; 0 is GTK_ENTRY_ICON_PRIMARY.
            lambda widget: gtk(
                "gtk_entry_set_icon_from_icon_name", ctypes.c_int, ctypes.c_char_p
            )(widget, 0, b"system-search-symbolic"),
            "GTK: an entry can show icons at either end; this one a search icon.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(maximumLength=8),
                "Qt Quick: maximumLength stops the field at 8 characters: type to see.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: Header draws a caption above the text box, WinUI's own way "
            "to label it."
        ),
    )
    return section(
        "A platform option",
        mi.TextInput(a11y_label="Plain", placeholder="Plain"),
        tweaked(mi.TextInput(a11y_label="Tweaked", placeholder="Tweaked"), tweak),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), checked(), playground(), platform_option())
