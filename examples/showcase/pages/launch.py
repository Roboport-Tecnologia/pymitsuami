"""Open in another app: mitsuami's examples/launch.rs.

- The page makes a text file, a web page, a file of a type no app opens,
  and a folder, in a folder of its own (`mitsuami launch example`, in the
  user's cache folder on Linux, the temporary folder elsewhere). Each Open
  button opens one in the app the platform picks for it, as a double-click
  in its file manager would: the text editor, the browser, the file
  manager.
- The platform decides what happens when no app is set for a type: macOS
  says so and offers to choose one, GNOME and Windows ask which app.
  Dismissing that is reported as cancelled.
- Open Link opens the address in the app set for its scheme: the browser
  for `https:`, the mail app for `mailto:`.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile
from pathlib import Path

import mitsuami as mi


def folder() -> Path:
    """The folder the example's files go in. Linux's temporary folder is
    shared by every user, who could make this folder first and plant links
    in it, so there it's the user's cache folder; macOS's and Windows' are
    per user."""
    if sys.platform in ("darwin", "win32"):
        base = Path(tempfile.gettempdir())
    else:
        cache = os.environ.get("XDG_CACHE_HOME", "")
        base = Path(cache) if os.path.isabs(cache) else Path.home() / ".cache"
    return base / "mitsuami launch example"


def things() -> list[tuple[str, Path]]:
    """The things to open, made if they're missing: title and path."""
    where = folder()
    files = [
        ("Text file", "Notes.txt", "Opened from mitsuami.\n"),
        (
            "Web page",
            "Page.html",
            "<!doctype html><title>mitsuami</title><h1>Opened from mitsuami</h1>\n",
        ),
        ("Unknown type", "Mystery.mitsuami-unknown", "No app opens this.\n"),
    ]
    with contextlib.suppress(OSError):
        (where / "A folder").mkdir(parents=True, exist_ok=True)
    result: list[tuple[str, Path]] = []
    for title, name, text in files:
        path = where / name
        if not path.exists():
            with contextlib.suppress(OSError):
                path.write_text(text)
        result.append((title, path))
    result.append(("Folder", where / "A folder"))
    return result


def outcome(what: str, request: mi.Request[None]) -> str:
    error = request.exception()
    if error is None:
        return f"Opened {what}."
    if isinstance(error, mi.RequestCancelledError):
        return f"{what}: cancelled."
    if (
        isinstance(error, mi.RequestError)
        and error.outcome == mi.RequestOutcome.UNAVAILABLE
    ):
        return f"No app opens {what}."
    return f"{what} couldn't be opened: {error}"


def thing(title: str, path: Path, status: mi.Text) -> mi.Node:
    def open_it() -> None:
        mi.launch(path).add_done_callback(
            lambda request: setattr(status, "text", outcome(path.name, request))
        )

    return mi.Row(
        mi.Text(title, grow=1),
        mi.Button("Open", a11y_label=f"Open {title}", on_clicked=open_it),
        gap=mi.Spacing.MD,
        align_items=mi.Align.CENTER,
    )


def page() -> mi.Node:
    status = mi.Text("", test_id="status")
    link = mi.TextInput("https://www.rust-lang.org", a11y_label="Address", grow=1)
    open_link = mi.Button("Open Link")

    @open_link.clicked.connect
    def open_url() -> None:
        url = link.text
        mi.launch_url(url).add_done_callback(
            lambda request: setattr(status, "text", outcome(url, request))
        )

    link.text_changed.connect(
        lambda text: setattr(open_link, "enabled", bool(text.strip()))
    )
    rows = [thing(title, path, status) for title, path in things()]
    return mi.Column(
        mi.Text(
            f"In {folder()}",
            text_color=mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL),
        ),
        mi.Group(mi.Column(*rows, gap=mi.Spacing.SM), title="Files"),
        mi.Group(
            mi.Row(link, open_link, gap=mi.Spacing.SM, align_items=mi.Align.CENTER),
            title="Links",
        ),
        status,
        padding=mi.Spacing.XL,
        gap=mi.Spacing.MD,
    )
