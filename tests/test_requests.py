"""Requests: each answered once, as a Request's value or exception."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

import mitsuami as mi
import ui


def test_the_clipboard_takes_text_and_gives_it_back() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        written = mi.set_clipboard_text("from pymitsuami")
        written.add_done_callback(lambda r: seen.append(("set", r.result())))
        yield
        yield
        mi.get_clipboard_text().then(lambda text: seen.append(("get", text)))
        yield
        yield

    ui.run_steps(steps)
    assert seen == [("set", None), ("get", "from pymitsuami")]


def test_a_window_captures_to_a_png(tmp_path: Path) -> None:
    target = tmp_path / "window.png"
    done: list[bool] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Column(mi.Text("Captured")), size=(200, 100))
        yield
        window.capture(target).then(lambda _: done.append(True))
        for _ in range(200):
            if done:
                break
            yield

    ui.run_steps(steps)
    assert done == [True]
    assert target.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(
    "kind",
    [
        "alert",
        # A GTK bug: a file dialog cancelled before its portal has the
        # parent window's handle crashes a later turn of the loop, now and
        # then. Reported to libmitsuami (2026-12-13); ARCHITECTURE.md §6.
        pytest.param(
            "dialog",
            marks=pytest.mark.skip(reason="GTK crashes cancelling a dialog early (§6)"),
        ),
    ],
)
def test_a_cancelled_request_ends_with_request_cancelled(kind: str) -> None:
    errors: list[BaseException | None] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", size=(200, 100))
        yield
        request = (
            mi.show_alert(
                "Delete?", "It can't be undone.", ["Delete", "Cancel"], window=window
            )
            if kind == "alert"
            else mi.open_files("Open", window=window)
        )
        request.add_done_callback(lambda r: errors.append(r.exception()))
        yield
        assert request.cancel()
        yield
        assert not request.cancel()

    ui.run_steps(steps)
    assert len(errors) == 1
    assert isinstance(errors[0], mi.RequestCancelledError)
