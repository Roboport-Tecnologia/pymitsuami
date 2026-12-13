"""Text: mitsuami's examples/text.rs.

- Every text style, from the platform's type ramp.
- A playground: a paragraph at a width and a line limit, in a colour,
  a weight, italics and an alignment, left to right or right to left.
- Selectable text, which can be selected and copied.
- A raw platform setting (a native tweak). Those are the options every
  platform's label shares: the rest is each one's own.
"""

from __future__ import annotations

import ctypes
from functools import cache
from typing import Any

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

PARAGRAPH = (
    "Being native on each platform is this toolkit's reason to exist. Widgets "
    "behave, size, animate and respond as the platform's own controls do, and "
    "text is set in the platform's own type ramp, wrapping and cut off as it "
    "wraps and cuts off."
)


def gallery() -> mi.Node:
    styles = [
        ("Large title", mi.TextStyle.LARGE_TITLE),
        ("Title", mi.TextStyle.TITLE),
        ("Headline", mi.TextStyle.HEADLINE),
        ("Body", mi.TextStyle.BODY),
        ("Callout", mi.TextStyle.CALLOUT),
        ("Caption", mi.TextStyle.CAPTION),
        ("Monospace", mi.TextStyle.MONOSPACE),
    ]
    return section(
        "Styles",
        mi.Column(
            *[mi.Text(name, text_style=style) for name, style in styles],
            gap=mi.Spacing.XS,
        ),
    )


COLORS = [
    ("Label", mi.Color.of_semantic(mi.SemanticColor.LABEL)),
    ("Secondary label", mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)),
    ("Accent", mi.Color.of_semantic(mi.SemanticColor.ACCENT)),
    ("Error", mi.Color.of_semantic(mi.SemanticColor.ERROR)),
    ("Warning", mi.Color.of_semantic(mi.SemanticColor.WARNING)),
    ("Success", mi.Color.of_semantic(mi.SemanticColor.SUCCESS)),
    ("Fixed purple", mi.Color.rgba(0x80, 0x40, 0xC0)),
]

WEIGHTS = [
    ("Regular", mi.FontWeight.REGULAR),
    ("Medium", mi.FontWeight.MEDIUM),
    ("Semibold", mi.FontWeight.SEMIBOLD),
    ("Bold", mi.FontWeight.BOLD),
]

ALIGNMENTS = [
    ("Start", mi.TextAlign.START),
    ("Center", mi.TextAlign.CENTER),
    ("End", mi.TextAlign.END),
]

TRUNCATIONS = [
    ("Start", mi.Truncation.START),
    ("Middle", mi.Truncation.MIDDLE),
    ("End", mi.Truncation.END),
]


def playground() -> mi.Node:
    """A paragraph and every option it takes."""
    paragraph = mi.Text(
        PARAGRAPH,
        max_lines=2,
        truncation=TRUNCATIONS[2][1],
        width=320,
        text_color=COLORS[0][1],
        font_weight=WEIGHTS[0][1],
        italic=False,
        text_align=ALIGNMENTS[0][1],
        text_direction=mi.TextDirection.LTR,
    )

    def lines_label(lines: float) -> str:
        return "Lines (all)" if int(lines) == 0 else f"Lines ({int(lines)})"

    lines_text = mi.Text(lines_label(2))
    lines = mi.Slider(label="Lines")
    lines.set_range(0, 6, 1)
    lines.value = 2

    @lines.number_changed.connect
    def set_lines(value: float) -> None:
        lines_text.text = lines_label(value)
        paragraph.max_lines = int(value)

    width_text = mi.Text("Width (320)")
    width = mi.Slider(label="Width")
    width.set_range(120, 480)
    width.value = 320

    @width.number_changed.connect
    def set_width(value: float) -> None:
        width_text.text = f"Width ({value:.0f})"
        paragraph.width = value

    def select(label: str, names: list[str], selected: int) -> mi.Select:
        return mi.Select(label=label, options=names, selected=selected)

    truncation = select("Cut off at", [n for n, _ in TRUNCATIONS], 2)
    truncation.selection_changed.connect(
        lambda i: setattr(paragraph, "truncation", TRUNCATIONS[i][1])
    )
    color = select("Colour", [n for n, _ in COLORS], 0)
    color.selection_changed.connect(
        lambda i: setattr(paragraph, "text_color", COLORS[i][1])
    )
    weight = select("Weight", [n for n, _ in WEIGHTS], 0)
    weight.selection_changed.connect(
        lambda i: setattr(paragraph, "font_weight", WEIGHTS[i][1])
    )
    align = select("Alignment", [n for n, _ in ALIGNMENTS], 0)
    align.selection_changed.connect(
        lambda i: setattr(paragraph, "text_align", ALIGNMENTS[i][1])
    )
    italic = mi.Switch("Italic")
    italic.toggled.connect(lambda on: setattr(paragraph, "italic", on))
    rtl = mi.Switch("Right to left")
    rtl.toggled.connect(
        lambda on: setattr(
            paragraph,
            "text_direction",
            mi.TextDirection.RTL if on else mi.TextDirection.LTR,
        )
    )

    return section(
        "Try it",
        mi.Grid(
            lines_text,
            lines,
            mi.Text("Cut off at"),
            mi.Row(truncation),
            width_text,
            width,
            mi.Text("Colour"),
            mi.Row(color),
            mi.Text("Weight"),
            mi.Row(weight),
            mi.Text("Alignment"),
            mi.Row(align),
            mi.Text("Italic"),
            mi.Row(italic),
            mi.Text("Right to left"),
            mi.Row(rtl),
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        paragraph,
    )


def selectable() -> mi.Node:
    """Text that can be selected and copied, beside a label that can't: drawn
    the same, as each platform draws a selectable label."""
    return section(
        "Selectable",
        mi.Grid(
            mi.Text("Licence key"),
            mi.Text("ABCD-1234-EFGH-5678", selectable=True),
            mi.Text("Machine"),
            mi.Text("Windows 98 SE, 64 MB", selectable=True),
            columns=[mi.Track.max_content(), mi.Track.max_content()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
        ),
        caption("Drag across the values to select them, and copy them."),
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native label."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                lambda view: objc(view).setAllowsExpansionToolTips_(True),
                "AppKit: allowsExpansionToolTips shows the whole text in a "
                "tooltip, under the pointer, when it's cut off.",
            ),
        ),
        gtk=Tweak(
            underline,
            "GTK: Pango attributes style runs of the text, here all of it underlined.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                # Text.MarkdownText.
                qt_set(textFormat=3),
                "Qt Quick: textFormat MarkdownText renders the text as Markdown.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: CharacterSpacing spreads the letters, in thousandths of an em."
        ),
    )
    # Markup only where the tweak renders it; elsewhere it would show as is.
    # On AppKit, a line too long to fit, for the tooltip.
    sample = per_toolkit(
        macos="text, cut off where the line ends: hover over it to read the "
        "rest, as Finder shows a file name too long for its column",
        gtk="text, as the tweak shows it",
        kde="text, with **some** of it _marked up_",
        windows="text, as the tweak shows it",
    )
    return section(
        "A platform option",
        mi.Text(f"Plain {sample}", max_lines=1),
        tweaked(mi.Text(f"Tweaked {sample}", max_lines=1), tweak),
        caption(tweak.about),
    )


@cache
def _pango() -> ctypes.CDLL:
    return ctypes.CDLL("libpango-1.0.so.0")


def pango(function: str, *argtypes: object, restype: object = None) -> Any:
    """A Pango function, through ctypes, as `gtk` reaches GTK's."""
    f = getattr(_pango(), function)
    f.argtypes = list(argtypes)
    f.restype = restype
    return f


def underline(label: int) -> None:
    """All of the label's text underlined, through Pango attributes."""
    attributes = pango("pango_attr_list_new", restype=ctypes.c_void_p)()
    # PANGO_UNDERLINE_SINGLE. The list takes the attribute.
    single = pango("pango_attr_underline_new", ctypes.c_int, restype=ctypes.c_void_p)
    pango("pango_attr_list_insert", ctypes.c_void_p, ctypes.c_void_p)(
        attributes, single(1)
    )
    # The label keeps its own reference.
    gtk("gtk_label_set_attributes", ctypes.c_void_p)(label, attributes)
    pango("pango_attr_list_unref", ctypes.c_void_p)(attributes)


def page() -> mi.Node:
    return page_of(gallery(), playground(), selectable(), platform_option())
