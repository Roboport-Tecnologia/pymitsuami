"""What the showcase's pages share: a heading, and picking what differs
per toolkit (an icon's name, mostly), as Rust's `platform!` does."""

from __future__ import annotations

import mitsuami as mi


def per_toolkit[T](*, macos: T, gtk: T, kde: T, windows: T) -> T:
    """What this toolkit takes, as Rust's `platform!` picks it."""
    return {
        mi.Toolkit.APPKIT: macos,
        mi.Toolkit.GTK: gtk,
        mi.Toolkit.QT: kde,
        mi.Toolkit.WINUI: windows,
    }[mi.toolkit()]


def heading(text: str) -> mi.Text:
    return mi.Text(text, text_style=mi.TextStyle.HEADLINE)


def section(title: str, *children: mi.Node) -> mi.Column:
    """A heading and what's under it, as every page's sections are."""
    return mi.Column(heading(title), *children, gap=mi.Spacing.MD)


def page(*sections: mi.Node) -> mi.Column:
    """A page: its sections, padded, apart."""
    return mi.Column(*sections, padding=mi.Spacing.XL, gap=mi.Spacing.XL)


def caption(text: str) -> mi.Text:
    return mi.Text(text, text_style=mi.TextStyle.CAPTION)


def not_ported(what: str) -> mi.Text:
    """A part of a Rust example the Python port leaves out, and why."""
    return caption(f"Not in the Python port yet: {what}.")
