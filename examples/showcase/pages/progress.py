"""Progress: mitsuami's examples/progress.rs.

- Bars at a few values, and one for work of unknown length.
- A playground: set the value, or make it indeterminate, or run a pretend
  download that connects first.
- A raw platform setting (a native tweak). Progress bars have no semantic
  options past the value: what platforms offer is each one's own.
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
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of

UNKNOWN = -1.0  # An indeterminate bar, which the platform animates.


def gallery() -> mi.Node:
    return section(
        "Values",
        mi.Grid(
            mi.Text("Not started"),
            mi.Progress(label="Not started", progress=0.0),
            mi.Text("A third"),
            mi.Progress(label="A third", progress=1 / 3),
            mi.Text("Done"),
            mi.Progress(label="Done", progress=1.0),
            # Animated as the platform animates it.
            mi.Text("Unknown"),
            mi.Progress(label="Unknown"),
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
    )


def playground() -> mi.Node:
    """One bar, its properties to change, and a task to drive it."""
    value = 40.0
    indeterminate = False
    bar = mi.Progress(label="Download", grow=1.0)
    caption_text = mi.Text("")
    # Rust's range_with=(0, 100): the default range.
    slider = mi.Slider(label="Value", value=value)
    unknown = mi.Switch("Indeterminate")
    download = mi.Button("Download")

    # Rust's Progress has a value and `indeterminate` apart; here one
    # property is both, negative for indeterminate.
    def show() -> None:
        caption_text.text = f"Value ({value:.0f}%)"
        bar.progress = UNKNOWN if indeterminate else value / 100

    def running(on: bool) -> None:
        slider.enabled = not on
        unknown.enabled = not on
        download.enabled = not on

    @slider.number_changed.connect
    def moved(number: float) -> None:
        nonlocal value
        value = number
        show()

    @unknown.toggled.connect
    def toggled(on: bool) -> None:
        nonlocal indeterminate
        indeterminate = on
        show()

    def set_value(number: float) -> None:
        nonlocal value
        value = number
        slider.value = number
        show()

    def set_indeterminate(on: bool) -> None:
        nonlocal indeterminate
        indeterminate = on
        unknown.checked = on
        show()

    @download.clicked.connect
    def start() -> None:
        # Rust awaits in a task (`spawn_local`, `sleep`); here timers.
        running(True)
        set_indeterminate(True)
        set_value(0)
        steps = 0

        def connected() -> None:
            set_indeterminate(False)

            def step() -> None:
                nonlocal steps
                steps += 1
                set_value(steps * 5.0)
                if steps == 20:
                    timer.cancel()
                    running(False)

            timer = mi.every(0.1, step)

        mi.after(1.0, connected)

    show()
    return section(
        "Try it",
        mi.Grid(
            caption_text,
            slider,
            mi.Text("Indeterminate"),
            unknown,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(bar, download, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def highlight_purple(address: int) -> None:
    """The Qt Quick item's palette's highlight in purple, as Rust sets it on
    the item's `palette` object. Through the grouped property's path:
    PySide6 can't convert the `QQuickPalette*` that `property("palette")`
    gives."""
    # Optional: only Qt builds need them, and `needs` checks first.
    from PySide6.QtCore import QObject  # ty: ignore[import-not-found]
    from PySide6.QtGui import QColor  # ty: ignore[import-not-found]
    from PySide6.QtQml import QQmlProperty  # ty: ignore[import-not-found]
    from shiboken6 import wrapInstance  # ty: ignore[import-not-found]

    item = wrapInstance(address, QObject)
    QQmlProperty(item, "palette.highlight").write(QColor("#8e44ad"))


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native bar."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSControlSizeSmall.
                lambda view: objc(view).setControlSize_(1),
                "AppKit: controlSize small draws a thinner bar, as in a status "
                "bar or a list row.",
            ),
        ),
        gtk=Tweak(
            # A GtkProgressBar.
            lambda widget: gtk("gtk_progress_bar_set_show_text", ctypes.c_int)(
                widget, True
            ),
            "GTK: show-text draws the percentage with the bar.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                highlight_purple,
                "Qt Quick: palette.highlight colours the filled part, in styles "
                "that draw it with the palette.",
            ),
        ),
        windows=windows_tweak("WinUI: ShowPaused draws the bar in its paused state."),
    )
    return section(
        "A platform option",
        mi.Progress(label="Plain", progress=0.6),
        tweaked(mi.Progress(label="Tweaked", progress=0.6), tweak),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
