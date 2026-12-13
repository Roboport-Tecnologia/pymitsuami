"""Button: mitsuami's examples/button.rs.

- Every role in every style, and disabled: what the semantic properties
  look like on this platform.
- A playground: pick the role, style, label and whether it's enabled.
- A suggested action: Commit, prominent among the others with the accent
  a default button has, but Return doesn't press it.
- Toggle buttons, which stay pressed until they're clicked again.
- Icons in colours of their own, as a bookmark picker has them: only the
  icon takes the colour, the caption and bezel stay the platform's.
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

ROLES = [
    ("Normal", mi.ButtonRole.NORMAL),
    ("Default", mi.ButtonRole.DEFAULT),
    ("Cancel", mi.ButtonRole.CANCEL),
    ("Destructive", mi.ButtonRole.DESTRUCTIVE),
]

STYLES = [
    ("Automatic", mi.ButtonStyle.AUTOMATIC),
    ("Bordered", mi.ButtonStyle.BORDERED),
    ("Borderless", mi.ButtonStyle.BORDERLESS),
    ("Prominent", mi.ButtonStyle.PROMINENT),
]


def gallery() -> mi.Node:
    """A row per role, a column per style, and the same disabled."""
    cells: list[mi.Node] = [
        mi.Text(h) for h in ("", "Bordered", "Borderless", "Disabled")
    ]
    for name, role in ROLES:
        cells += [
            mi.Text(name),
            mi.Row(mi.Button(name, role=role)),
            mi.Row(mi.Button(name, role=role, style=mi.ButtonStyle.BORDERLESS)),
            mi.Row(mi.Button(name, role=role, enabled=False)),
        ]
    return section(
        "Roles and styles",
        mi.Grid(
            *cells,
            columns=[mi.Track.max_content()] * 4,
            column_gap=mi.Spacing.LG,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
    )


def playground() -> mi.Node:
    """One button, and its properties to change."""
    button = mi.Button("Save", role=mi.ButtonRole.DEFAULT)
    clicks = mi.Text("Not clicked yet")
    count = 0

    @button.clicked.connect
    def clicked() -> None:
        nonlocal count
        count += 1
        clicks.text = "Clicked once" if count == 1 else f"Clicked {count} times"

    role = mi.Select(label="Role", options=[n for n, _ in ROLES], selected=1)
    role.selection_changed.connect(lambda i: setattr(button, "role", ROLES[i][1]))
    style = mi.Select(label="Style", options=[n for n, _ in STYLES], selected=0)
    style.selection_changed.connect(lambda i: setattr(button, "style", STYLES[i][1]))
    label = mi.TextInput("Save", a11y_label="Label")
    label.text_changed.connect(lambda text: setattr(button, "text", text))
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(button, "enabled", on))

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Role"),
            mi.Row(role),
            mi.Text("Style"),
            mi.Row(style),
            mi.Text("Label"),
            label,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(button, clicks, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def suggested() -> mi.Node:
    """The action a view suggests among others, in the accent fill, as a Git
    client's Commit: unlike a default button, it doesn't take Return."""
    done = mi.Text("Nothing done yet")
    stash = mi.Button("Stash", on_clicked=lambda: setattr(done, "text", "Stashed"))
    commit = mi.Button(
        "Commit",
        style=mi.ButtonStyle.PROMINENT,
        on_clicked=lambda: setattr(done, "text", "Committed"),
    )
    return section(
        "A suggested action",
        mi.Row(stash, commit, done, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def toggles() -> mi.Node:
    """Buttons that stay pressed, bordered and borderless, one with only an
    icon, as a text editor's formatting bar has them."""
    icon = per_toolkit(
        macos="italic",
        gtk="format-text-italic-symbolic",
        kde="format-text-italic",
        windows="",
    )
    bold = mi.ToggleButton("Bold", checked=True)
    italic = mi.ToggleButton("Italic", icon=icon, icon_only=True)
    # Rust binds both bold buttons to one signal: here each follows the other.
    bold_borderless = mi.ToggleButton(
        "Bold", checked=True, style=mi.ButtonStyle.BORDERLESS
    )
    state = mi.Text("Bold")

    def update() -> None:
        names = {
            (True, True): "Bold and italic",
            (True, False): "Bold",
            (False, True): "Italic",
            (False, False): "Plain",
        }
        state.text = names[(bold.checked, italic.checked)]

    def bold_from(source: mi.ToggleButton, other: mi.ToggleButton) -> None:
        @source.toggled.connect
        def follow(on: bool) -> None:
            other.checked = on
            update()

    bold_from(bold, bold_borderless)
    bold_from(bold_borderless, bold)
    italic.toggled.connect(lambda _: update())
    return section(
        "Toggle buttons",
        mi.Row(
            bold,
            italic,
            bold_borderless,
            state,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
    )


def icon_colors() -> mi.Node:
    """A bookmark per colour, as a Git client's bookmark picker: the icon takes
    the colour, the rest of the button stays the platform's."""
    icon = per_toolkit(
        macos="bookmark.fill",
        gtk="user-bookmarks-symbolic",
        kde="bookmarks",
        windows="",
    )
    colors = [
        ("Red", mi.Color.rgba(230, 60, 60)),
        ("Orange", mi.Color.rgba(240, 150, 30)),
        ("Green", mi.Color.rgba(50, 170, 80)),
        ("Blue", mi.Color.rgba(50, 120, 230)),
    ]
    picked = mi.Text("Bookmark: None")

    def pick(name: str) -> None:
        picked.text = f"Bookmark: {name}"

    buttons = [
        mi.Button(
            name,
            icon=icon,
            icon_only=True,
            text_color=color,
            style=mi.ButtonStyle.BORDERLESS,
            on_clicked=lambda name=name: pick(name),
        )
        for name, color in colors
    ]
    starred = mi.ToggleButton(
        "Bookmarked", checked=True, icon=icon, text_color=mi.Color.rgba(240, 150, 30)
    )
    return section(
        "Icon colours",
        mi.Row(*buttons, picked, gap=mi.Spacing.SM, align_items=mi.Align.CENTER),
        mi.Row(starred, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native button."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSControlSizeLarge.
                lambda view: objc(view).setControlSize_(3),
                "AppKit: controlSize large makes a larger button, as macOS uses "
                "in sheets and onboarding.",
            ),
        ),
        gtk=Tweak(
            lambda widget: gtk("gtk_widget_add_css_class", ctypes.c_char_p)(
                widget, b"circular"
            ),
            "GTK: the circular style class rounds the button's ends.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(padding=16.0),
                "Qt Quick: a padding of 16 puts more room around the caption.",
            ),
        ),
        windows=windows_tweak("WinUI: a CornerRadius of 16 rounds the button's ends."),
    )
    return section(
        "A platform option",
        mi.Row(
            mi.Button("Default", role=mi.ButtonRole.DEFAULT),
            tweaked(mi.Button("Tweaked", role=mi.ButtonRole.DEFAULT), tweak),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(
        gallery(),
        playground(),
        suggested(),
        toggles(),
        icon_colors(),
        platform_option(),
    )
