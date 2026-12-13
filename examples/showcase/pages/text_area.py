"""Text area: mitsuami's examples/text_area.rs.

- A feedback form: Return starts a new line in the message, and the
  button sends it. Past 280 characters the message has an error, and
  can't be sent: GTK marks it red, and everywhere it's read as invalid.
- A build log, in the monospace text style: Start adds a line every
  few tenths of a second, and the log keeps its end in view
  (`follows_end`). Scroll up and it stays where you are, as a terminal
  does; scroll back to the end and it follows again. "Save…" opens the
  platform's save dialog, named build.log, with log files first and every
  file as a second filter, in the folder it last saved to, and writes the
  log there.
- A playground: how many lines tall it is, whether its lines wrap,
  read-only, enabled, and what the text holds.
- A raw platform setting (a native tweak). Lines, wrapping, read-only
  and a placeholder are the options text areas have in common (AppKit's and
  GTK's show no placeholder); the rest is each platform's own.
"""

from __future__ import annotations

import ctypes
from pathlib import Path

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

# What a message can hold, as a short form's limit.
LIMIT = 280


def feedback() -> mi.Node:
    subject = mi.TextInput(a11y_label="Subject", placeholder="Subject")
    message = mi.TextArea(a11y_label="Message", placeholder="What happened?", lines=5)
    status = caption("Return starts a new line; the button sends it")
    status.grow = 1
    send = mi.Button("Send", role=mi.ButtonRole.DEFAULT, enabled=False)
    sent: str | None = None

    def update() -> None:
        over = max(len(message.text) - LIMIT, 0)
        error = f"{over} characters over the {LIMIT} a message can have" if over else ""
        message.error = error
        send.enabled = message.text.strip() != "" and over == 0
        if error:
            status.text = error
        elif sent is None:
            status.text = "Return starts a new line; the button sends it"
        else:
            status.text = f"Sent “{sent}”" if sent else "Sent"

    @send.clicked.connect
    def send_it() -> None:
        nonlocal sent
        sent = subject.text
        message.text = ""
        update()

    message.text_changed.connect(lambda _: update())
    return section(
        "Feedback",
        subject,
        message,
        mi.Row(status, send, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


STEPS = ["Resolving", "Downloading", "Compiling", "Linking", "Testing"]


def build_log() -> mi.Node:
    """A log that grows while it runs, in the fixed-width font."""
    log = mi.TextArea(
        a11y_label="Build log",
        lines=6,
        read_only=True,
        line_wrap=False,
        text_style=mi.TextStyle.MONOSPACE,
        follows_end=True,
    )
    status = caption("0 lines")
    status.grow = 1
    status.max_lines = 1
    clear = mi.Button("Clear")
    save = mi.Button("Save…", enabled=False)
    start = mi.Button("Start")
    timer: mi.Timer | None = None
    line = 0
    # Where it was last saved, and what came of it.
    saved_in: Path | None = None
    saved = ""

    def update() -> None:
        running = timer is not None
        lines = len(log.text.splitlines())
        status.text = f"{lines} lines. {saved}" if saved else f"{lines} lines"
        clear.enabled = not running
        save.enabled = not running and log.text != ""
        start.text = "Stop" if running else "Start"

    def stop() -> None:
        nonlocal timer
        if timer is not None:
            timer.cancel()
            timer = None

    def tick() -> None:
        nonlocal line
        line += 1
        step = STEPS[(line - 1) * len(STEPS) // 60]
        text = f"{line:>3}  {step} unit {line}\n"
        if line == 60:
            text += "     Finished\n"
            stop()
        log.text += text
        update()

    @start.clicked.connect
    def start_or_stop() -> None:
        nonlocal timer, line
        if timer is not None:
            stop()
        else:
            line = 0
            timer = mi.every(0.25, tick)
        update()

    @clear.clicked.connect
    def clear_log() -> None:
        log.text = ""
        update()

    @save.clicked.connect
    def save_log() -> None:
        text = log.text

        def write(path: Path | None) -> None:
            nonlocal saved, saved_in
            if path is None or log.is_destroyed:
                return
            try:
                path.write_text(text)
                saved = f"Saved to {path}"
            except OSError as error:
                saved = f"Not saved: {error}"
            saved_in = path.parent
            update()

        mi.save_file(
            "Save build log",
            name="build.log",
            filters=[
                mi.FileFilter("Log files", ["log", "txt"]),
                # No extensions: every file.
                mi.FileFilter("All files", []),
            ],
            start_folder=saved_in,
        ).then(write)

    # A run stopped by leaving the page ends with it.
    log.destroyed.connect(stop)
    return section(
        "Build log",
        log,
        mi.Row(
            status, clear, save, start, gap=mi.Spacing.MD, align_items=mi.Align.CENTER
        ),
    )


def playground() -> mi.Node:
    """One area, and switches for what it can be."""
    area = mi.TextArea(
        "Edit me.\nEach line ends in a newline, and a line longer than the area is "
        "wide wraps, unless it's told not to.",
        a11y_label="Playground",
        lines=3,
    )
    status = caption("")

    def update(text: str) -> None:
        status.text = (
            f"{len(text.splitlines())} lines, {len(text.split())} words, "
            f"{len(text)} characters"
        )

    area.text_changed.connect(update)
    update(area.text)
    lines = mi.NumberInput(label="Lines")
    lines.set_range(1, 12)
    lines.value = 3
    lines.number_changed.connect(lambda n: setattr(area, "lines", int(n)))
    wrap = mi.Switch("Wraps", checked=True)
    wrap.toggled.connect(lambda on: setattr(area, "line_wrap", on))
    read_only = mi.Switch("Read-only")
    read_only.toggled.connect(lambda on: setattr(area, "read_only", on))
    enabled = mi.Switch("Enabled", checked=True)
    enabled.toggled.connect(lambda on: setattr(area, "enabled", on))
    return section(
        "Try it",
        area,
        mi.Grid(
            mi.Text("Lines"),
            lines,
            mi.Text("Wraps"),
            wrap,
            mi.Text("Read-only"),
            read_only,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        status,
    )


SAMPLE = (
    "A line long enough to wrap, or not, as the platform sets it: recieve, teh.\n"
    "A second line."
)


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native text area."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                lambda view: objc(view).setContinuousSpellCheckingEnabled_(True),
                "AppKit: continuous spell checking underlines words as you type.",
            ),
        ),
        gtk=Tweak(
            lambda view: gtk("gtk_text_view_set_monospace", ctypes.c_int)(view, True),
            "GTK: monospace sets the text in the fixed-width font.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                # TextEdit.WrapAnywhere.
                qt_set(wrapMode=3),
                "Qt Quick: wrapMode WrapAnywhere breaks lines anywhere, even inside "
                "a word, instead of between words.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: Header draws a caption above the text box, WinUI's own way to "
            "label it."
        ),
    )
    return section(
        "A platform option",
        mi.TextArea(SAMPLE, a11y_label="Plain"),
        tweaked(mi.TextArea(SAMPLE, a11y_label="Tweaked"), tweak),
        caption(tweak.about),
    )


def page() -> mi.Node:
    return page_of(feedback(), build_log(), playground(), platform_option())
