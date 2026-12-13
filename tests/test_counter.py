"""The Pythonic layer: examples/counter.py, and what its classes promise."""

from __future__ import annotations

from collections.abc import Iterator

import counter
import pytest
import ui

import mitsuami as mi
from mitsuami import raw


def test_counter_counts_clicks() -> None:
    seen: list[str] = []

    def steps() -> Iterator[None]:
        window = counter.build()
        yield
        ui.click(ui.by_text(window, "Click me"))
        yield
        seen.append(ui.name(ui.by_text(window, "Clicked 1 times")))

    ui.run_steps(steps)
    assert seen == ["Clicked 1 times"]


def test_properties_read_back_their_default_then_what_was_set() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        button = mi.Button("Save")
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
        seen.extend([button.label, button.enabled, button.button_role, button.shrink])
        button.enabled = False
        button.button_role = mi.ButtonRole.CANCEL
        button.gap = mi.Spacing.SM
        seen.extend([button.enabled, button.button_role, button.gap])
        assert window.content is not None
        yield

    ui.run_steps(steps)
    assert seen == [
        "Save",
        True,
        mi.ButtonRole.NORMAL,
        1.0,
        False,
        mi.ButtonRole.CANCEL,
        mi.Length.spacing(mi.Spacing.SM),
    ]


def test_a_property_follows_what_the_user_typed() -> None:
    seen: list[str] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(placeholder="Name", a11y_label="Name")
        changes: list[str] = []
        field.text_changed.connect(changes.append)
        window = mi.Window("Test", mi.Column(field), size=(200, 100))
        yield
        node = ui.query(window, raw.MIMI_NODE_QUERY_KIND_LABEL_ROP, "Name")[0]
        ui.focus(node)
        ui.type_text(node, "Ada")
        yield
        seen.extend([field.value, changes[-1]])

    ui.run_steps(steps)
    assert seen == ["Ada", "Ada"]


def test_a_refused_call_raises_with_the_librarys_message() -> None:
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

    ui.run_steps(steps)
    assert errors[0].result == mi.Result.ERROR_HANDLE_INVALID
    assert errors[0].function == "mimiSetTextProperty"
    assert errors[0].message_id is not None


def test_a_handlers_exception_ends_the_run_and_is_raised() -> None:
    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        yield
        raise LookupError("from a handler")

    with pytest.raises(LookupError, match="from a handler"):
        ui.run_steps(steps)


def test_calls_off_the_apps_thread_are_refused() -> None:
    with pytest.raises(RuntimeError, match="isn't running"):
        mi.Text("no app")
