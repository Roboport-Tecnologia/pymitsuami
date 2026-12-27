"""Requests: each answered once, as a Request's value or exception."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import mitsuami as mi
from mitsuami import testing as t


def test_the_clipboard_takes_text_and_gives_it_back(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
    assert seen == [("set", None), ("get", "from pymitsuami")]


def test_a_window_captures_to_a_png(
    mitsuami_app: Callable[..., None], tmp_path: Path
) -> None:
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

    mitsuami_app(steps)
    assert done == [True]
    assert target.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# A dialog cancelled as it shows: GTK's portal chooser once crashed on it
# (fixed in libmitsuami b5c2372).
@pytest.mark.parametrize("kind", ["alert", "dialog"])
def test_a_cancelled_request_ends_with_request_cancelled(
    mitsuami_app: Callable[..., None], kind: str
) -> None:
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
        # On a later turn, not always the next: until then it can be
        # cancelled again.
        yield from t.until(lambda: errors)
        assert not request.cancel()

    mitsuami_app(steps)
    assert len(errors) == 1
    assert isinstance(errors[0], mi.RequestCancelledError)


def test_a_request_open_as_the_app_ends_is_answered_once(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
    assert len(answers) == 1
    assert held[0].done()


def test_one_string_where_several_are_asked_for_is_refused(
    mitsuami_app: Callable[..., None], tmp_path: Path
) -> None:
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

    mitsuami_app(steps)
    assert seen == ["refused", "refused", "refused", True, ("One", "Two")]


# Testing's scripted services answer what a user or the platform would:
# what each request's answer becomes in Python.


def test_an_alerts_answer_is_its_buttons_index(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Text("Alert"), size=(200, 100))
        alert = mi.show_alert(
            "Save changes?",
            "They're lost otherwise.",
            ["Save", "Discard"],
            window=window,
        )
        request = yield from t.next_request(mi.ScriptedRequestKind.ALERT)
        seen.extend([request.title, request.message, request.buttons])
        request.choose(1)
        yield from t.until(alert.done)
        seen.append(alert.result())

    mitsuami_app(steps, scripted=True)
    assert seen == [
        "Save changes?",
        "They're lost otherwise.",
        ("Save", "Discard"),
        1,
    ]


def test_a_dialogs_answer_is_its_paths(
    mitsuami_app: Callable[..., None], tmp_path: Path
) -> None:
    seen: list[object] = []
    chosen = [tmp_path / "a.txt", tmp_path / "b.txt"]

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Text("Files"), size=(200, 100))
        opened = mi.open_files("Open", multiple=True, window=window)
        dialog = yield from t.next_request(mi.ScriptedRequestKind.OPEN_FILE)
        dialog.open(*chosen)
        saved = mi.save_file("Save", name="report.txt", window=window)
        save = yield from t.next_request(mi.ScriptedRequestKind.SAVE_FILE)
        seen.append(save.default_name)
        save.save(None)
        yield from t.until(lambda: opened.done() and saved.done())
        seen.extend([opened.result(), saved.result()])

    mitsuami_app(steps, scripted=True)
    assert seen == ["report.txt", tuple(chosen), None]


def test_a_failed_trash_raises_with_the_platforms_message(
    mitsuami_app: Callable[..., None], tmp_path: Path
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Trash"), size=(200, 100))
        trashed = mi.move_to_trash([tmp_path / "gone.txt"])
        trash = yield from t.next_request(mi.ScriptedRequestKind.TRASH)
        trash.answer(mi.RequestOutcome.FAILED, "no trash here")
        yield from t.until(trashed.done)
        try:
            trashed.result()
        except mi.RequestError as error:
            seen.extend([error.outcome, error.message])

    mitsuami_app(steps, scripted=True)
    assert seen == [mi.RequestOutcome.FAILED, "no trash here"]


def test_the_scripted_clipboard_holds_what_the_app_set(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Clipboard"), size=(200, 100))
        t.set_clipboard_text("from the test")
        got = mi.get_clipboard_text()
        yield from t.until(got.done)
        seen.append(got.result())
        written = mi.set_clipboard_text("from the app")
        yield from t.until(written.done)
        seen.append(t.clipboard_text())

    mitsuami_app(steps, scripted=True)
    assert seen == ["from the test", "from the app"]
