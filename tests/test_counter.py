"""The Pythonic layer: examples/counter.py, and what its classes promise."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

import counter
import mitsuami as mi
from mitsuami import testing as t


def test_counter_counts_clicks(mitsuami_app: Callable[..., None]) -> None:
    seen: list[str] = []

    def steps() -> Iterator[None]:
        window = counter.build()
        yield
        t.activate(t.one(t.by_text(window, "Click me")))
        yield
        seen.append(t.accessible_name(t.one(t.by_text(window, "Clicked 1 times"))))

    mitsuami_app(steps)
    assert seen == ["Clicked 1 times"]


def test_properties_read_back_their_default_then_what_was_set(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        button = mi.Button("Save")
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
        seen.extend([button.text, button.enabled, button.role, button.shrink])
        button.enabled = False
        button.role = mi.ButtonRole.CANCEL
        button.gap = mi.Spacing.SM
        seen.extend([button.enabled, button.role, button.gap])
        assert window.content is not None
        yield

    mitsuami_app(steps)
    assert seen == [
        "Save",
        True,
        mi.ButtonRole.NORMAL,
        1.0,
        False,
        mi.ButtonRole.CANCEL,
        mi.Length.spacing(mi.Spacing.SM),
    ]


def test_a_property_follows_what_the_user_typed(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[str] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(placeholder="Name", a11y_label="Name")
        changes: list[str] = []
        field.text_changed.connect(changes.append)
        window = mi.Window("Test", mi.Column(field), size=(200, 100))
        yield
        node = t.one(t.by_label(window, "Name"))
        t.focus_as_user(node)
        t.type_text(node, "Ada")
        yield
        seen.extend([field.text, changes[-1]])

    mitsuami_app(steps)
    assert seen == ["Ada", "Ada"]


def test_a_refused_call_raises_with_the_librarys_message(
    mitsuami_app: Callable[..., None],
) -> None:
    errors: list[mi.MitsuamiError] = []

    def steps() -> Iterator[None]:
        text = mi.Text("gone")
        mi.Window("Test", mi.Column(text), size=(200, 100))
        text.destroy()
        # Destroyed: every call on it fails, and says why.
        with pytest.raises(mi.MitsuamiError) as raised:
            text.text = "again"
        errors.append(raised.value)
        yield

    mitsuami_app(steps)
    assert errors[0].result == mi.Result.ERROR_HANDLE_INVALID
    assert errors[0].function == "mimiSetTextProperty"
    assert errors[0].message_id is not None


def test_a_handlers_exception_ends_the_run_and_is_raised(
    mitsuami_app: Callable[..., None],
) -> None:
    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        yield
        raise LookupError("from a handler")

    with pytest.raises(LookupError, match="from a handler"):
        mitsuami_app(steps)


def test_calls_off_the_apps_thread_are_refused() -> None:
    with pytest.raises(RuntimeError, match="isn't running"):
        mi.Text("no app")
