"""Spinner: mitsuami's examples/spinner.rs.

- A spinner running and one stopped: stopped, it shows nothing but keeps
  its place.
- A playground: start and stop it, or run a pretend load.
- A raw platform setting (a native tweak): a different one on each
  platform, since each has its own.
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


def beside(spinner: mi.Spinner, text: mi.Text) -> mi.Row:
    """A spinner beside what it's for, as apps show them."""
    return mi.Row(spinner, text, gap=mi.Spacing.SM, align_items=mi.Align.CENTER)


def gallery() -> mi.Node:
    return section(
        "States",
        beside(mi.Spinner(label="Running", running=True), mi.Text("Running")),
        beside(
            mi.Spinner(label="Stopped", running=False),
            mi.Text("Stopped: nothing shows, and the text stays put"),
        ),
    )


def playground() -> mi.Node:
    """One spinner, started and stopped by hand or by a task."""
    spinner = mi.Spinner(label="Photos", running=True)
    said = mi.Text("Loading photos…")
    switch = mi.Switch("Running", checked=True)
    load = mi.Button("Load for two seconds")

    def run(on: bool) -> None:
        spinner.running = on
        switch.checked = on
        said.text = "Loading photos…" if on else "Photos loaded"

    def loading(on: bool) -> None:
        switch.enabled = not on
        load.enabled = not on

    switch.toggled.connect(run)

    @load.clicked.connect
    def start() -> None:
        # Rust awaits in a task (`spawn_local`, `sleep`); here a timer.
        loading(True)
        run(True)

        def done() -> None:
            run(False)
            loading(False)

        mi.after(2.0, done)

    return section(
        "Try it",
        mi.Row(
            mi.Text("Running"),
            switch,
            load,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        beside(spinner, said),
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native spinner."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSControlSizeSmall.
                lambda view: objc(view).setControlSize_(1),
                "AppKit: controlSize small, as in a text field or a list row.",
            ),
        ),
        gtk=Tweak(
            lambda widget: gtk(
                "gtk_widget_set_size_request", ctypes.c_int, ctypes.c_int
            )(widget, 32, 32),
            "GTK: a 32 px size request, as GNOME shows a page that's loading.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(implicitWidth=48.0, implicitHeight=48.0),
                "Qt Quick: a larger implicit size, as Kirigami pages show one "
                "while loading.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: a ProgressRing can show a value: IsIndeterminate off, at 60 %."
        ),
    )
    return section(
        "A platform option",
        beside(mi.Spinner(label="Plain", running=True), mi.Text("Plain")),
        beside(
            tweaked(mi.Spinner(label="Tweaked", running=True), tweak),
            mi.Text("Tweaked"),
        ),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
