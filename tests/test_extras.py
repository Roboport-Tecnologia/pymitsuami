"""MIMI_ROP_extras' controls, as mitsuami.extras makes them."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

import mitsuami as mi
import ui
from mitsuami import extras, raw


def test_a_text_area_follows_what_the_user_types() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        area = extras.TextArea(placeholder="Notes", value="Hi", height=80)
        area.area.a11y_label = "Notes"
        mi.Window("Test", mi.Column(area), size=(240, 0))
        seen.extend(
            [
                isinstance(area.area, mi.TextArea),
                area.children == (area.area,),
                area.value,
                area.placeholder,
            ]
        )
        # Typing goes where the caret is, which the toolkit puts at the end
        # (GTK) or the start (Qt) of a text set: type into an empty one.
        area.value = ""
        yield
        ui.type_text(area.area.handle, "Typed")
        yield
        seen.append(area.value)
        area.value = "Reset"
        area.placeholder = "More notes"
        seen.extend([area.area.text, area.placeholder])

    ui.run_steps(steps, extensions=[extras.EXTENSION_NAME])
    assert seen == [True, True, "Hi", "Notes", "Typed", "Reset", "More notes"]


def test_a_field_shows_its_error() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        field = mi.TextInput(a11y_label="Name")
        holder = mi.Column(field)
        checked = extras.FieldWithError(field, field)
        mi.Window("Test", mi.Column(holder, checked), size=(240, 0))
        seen.extend([field.parent is checked, holder.children == ()])
        checked.error = "Required"
        yield
        seen.extend([description(field.handle), checked.error])

    ui.run_steps(steps, extensions=[extras.EXTENSION_NAME])
    assert seen == [True, True, "Required", "Required"]


def test_a_control_needs_its_extension() -> None:
    errors: list[str] = []

    def steps() -> Iterator[None]:
        with pytest.raises(RuntimeError) as caught:
            extras.TextArea()
        errors.append(str(caught.value))
        yield

    ui.run_steps(steps)
    assert errors == ["TextArea is MIMI_ROP_extras's: enable it in run(extensions=...)"]


def description(node: object) -> str:
    count = raw.ffi.new("uint32_t *")
    which = raw.MIMI_A11Y_TEXT_DESCRIPTION_ROP
    assert raw.MIMI_SUCCEEDED(
        raw.mimiGetA11yTextROP(node, which, 0, count, raw.ffi.NULL)
    )
    text = raw.ffi.new("char[]", count[0])
    assert raw.MIMI_SUCCEEDED(
        raw.mimiGetA11yTextROP(node, which, count[0], count, text)
    )
    return raw.utf8(text)
