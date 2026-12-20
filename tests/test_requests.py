"""Requests: each answered once, as a Request's value or exception."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

import mitsuami as mi
import ui
from mitsuami import raw
from mitsuami._errors import check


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


# Testing's scripted services answer what a user or the platform would:
# what each request's answer becomes in Python.
_APP = mi._core.APP


def _check(result: int) -> None:
    check(result, "MIMI_ROP_testing")


def test_an_alerts_answer_is_its_buttons_index() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Text("Alert"), size=(200, 100))
        alert = mi.show_alert(
            "Save changes?",
            "They're lost otherwise.",
            ["Save", "Discard"],
            window=window,
        )
        found: list[int] = []
        yield from ui.take_request(raw.MIMI_SCRIPTED_REQUEST_KIND_ALERT_ROP, found)
        info = ui.request_info(found[0])
        buttons = [ui.c_text(info.buttons[i]) for i in range(info.buttonCount)]
        seen.extend([ui.c_text(info.title), buttons])
        _check(raw.mimiAnswerAlertROP(_APP.instance, found[0], 1))
        yield from ui.until(alert.done)
        seen.append(alert.result())

    ui.run_steps(steps, scripted=True)
    assert seen == ["Save changes?", ["Save", "Discard"], 1]


def test_a_dialogs_answer_is_its_paths(tmp_path: Path) -> None:
    seen: list[object] = []
    chosen = [tmp_path / "a.txt", tmp_path / "b.txt"]

    def steps() -> Iterator[None]:
        window = mi.Window("Test", mi.Text("Files"), size=(200, 100))
        opened = mi.open_files("Open", multiple=True, window=window)
        found: list[int] = []
        yield from ui.take_request(raw.MIMI_SCRIPTED_REQUEST_KIND_OPEN_FILE_ROP, found)
        paths = [raw.ffi.new("char[]", os.fsencode(p)) for p in chosen]
        array = raw.ffi.new("const char *[]", paths)
        _check(raw.mimiAnswerOpenFileROP(_APP.instance, found[0], len(paths), array))
        saved = mi.save_file("Save", name="report.txt", window=window)
        yield from ui.take_request(raw.MIMI_SCRIPTED_REQUEST_KIND_SAVE_FILE_ROP, found)
        info = ui.request_info(found[1])
        seen.append(ui.c_text(info.defaultName))
        _check(raw.mimiAnswerSaveFileROP(_APP.instance, found[1], raw.ffi.NULL))
        yield from ui.until(lambda: opened.done() and saved.done())
        seen.extend([opened.result(), saved.result()])

    ui.run_steps(steps, scripted=True)
    assert seen == ["report.txt", tuple(chosen), None]


def test_a_failed_trash_raises_with_the_platforms_message(tmp_path: Path) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Trash"), size=(200, 100))
        trashed = mi.move_to_trash([tmp_path / "gone.txt"])
        found: list[int] = []
        yield from ui.take_request(raw.MIMI_SCRIPTED_REQUEST_KIND_TRASH_ROP, found)
        _check(
            raw.mimiAnswerScriptedRequestROP(
                _APP.instance,
                found[0],
                raw.MIMI_REQUEST_OUTCOME_FAILED,
                b"no trash here",
            )
        )
        yield from ui.until(trashed.done)
        try:
            trashed.result()
        except mi.RequestError as error:
            seen.extend([error.outcome, error.message])

    ui.run_steps(steps, scripted=True)
    assert seen == [mi.RequestOutcome.FAILED, "no trash here"]


def test_the_scripted_clipboard_holds_what_the_app_set() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Clipboard"), size=(200, 100))
        _check(raw.mimiSetScriptedClipboardTextROP(_APP.instance, b"from the test"))
        got = mi.get_clipboard_text()
        yield from ui.until(got.done)
        seen.append(got.result())
        written = mi.set_clipboard_text("from the app")
        yield from ui.until(written.done)
        has = raw.ffi.new("MimiBool32 *")
        count = raw.ffi.new("uint32_t *")
        text = raw.ffi.new("char[]", 64)
        _check(raw.mimiGetScriptedClipboardTextROP(_APP.instance, has, 64, count, text))
        seen.append(ui.c_text(text))

    ui.run_steps(steps, scripted=True)
    assert seen == ["from the test", "from the app"]
