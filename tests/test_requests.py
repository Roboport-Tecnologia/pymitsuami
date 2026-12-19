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


# A dialog cancelled as it shows: GTK's portal chooser once crashed on it
# (fixed in libmitsuami b5c2372).
@pytest.mark.parametrize("kind", ["alert", "dialog"])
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


def test_a_request_open_as_the_app_ends_is_answered_once() -> None:
    # Its listener hears the one answer the library sends as the instance
    # goes: the request is done, its callback ran once.
    answers: list[object] = []
    held: list[mi.Request[int | None]] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        yield
        alert = mi.show_alert("Still open", "The app ends before it's answered.")
        alert.add_done_callback(lambda request: answers.append(request))
        held.append(alert)
        yield
        mi.exit()
        yield

    ui.run_steps(steps)
    assert len(answers) == 1
    assert held[0].done()


def test_one_string_where_several_are_asked_for_is_refused(tmp_path: Path) -> None:
    # Python would take each character for a path or an option: "./a"
    # would trash "." first.
    kept = tmp_path / "kept.txt"
    kept.write_text("kept")
    seen: list[object] = []

    def steps() -> Iterator[None]:
        select = mi.Select(options=["One", "Two"])
        mi.Window("Test", select, size=(200, 100))
        for call in (
            lambda: mi.move_to_trash(str(kept)),
            # One path where several are asked for: what the test refuses.
            lambda: mi.move_to_trash(kept),  # ty: ignore[invalid-argument-type]
            lambda: setattr(select, "options", "Three"),
        ):
            try:
                call()
            except TypeError:
                seen.append("refused")
        seen.extend([kept.exists(), select.options])
        yield

    ui.run_steps(steps)
    assert seen == ["refused", "refused", "refused", True, ("One", "Two")]
