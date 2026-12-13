"""Progress: mitsuami's examples/progress.rs.

- Bars at a few values, and one for work of unknown length.
- A playground: set the value, or make it indeterminate, or run a pretend
  download that connects first.
- A raw platform setting (a native tweak). Progress bars have no semantic
  options past the value: what platforms offer is each one's own.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import not_ported, section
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


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native bar."""
    return section(
        "A platform option",
        mi.Progress(label="Plain", progress=0.6),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
