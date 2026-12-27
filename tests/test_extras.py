"""MIMI_ROP_extras' controls, as mitsuami.extras makes them."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import mitsuami as mi
from mitsuami import extras, raw
from mitsuami import testing as t


def test_a_text_area_follows_what_the_user_types(
    mitsuami_app: Callable[..., None],
) -> None:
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
        t.type_text(area.area, "Typed")
        yield
        seen.append(area.value)
        area.value = "Reset"
        area.placeholder = "More notes"
        seen.extend([area.area.text, area.placeholder])

    mitsuami_app(steps, extensions=[extras.EXTENSION_NAME])
    assert seen == [True, True, "Hi", "Notes", "Typed", "Reset", "More notes"]


def test_a_field_shows_its_error(mitsuami_app: Callable[..., None]) -> None:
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

    mitsuami_app(steps, extensions=[extras.EXTENSION_NAME])
    assert seen == [True, True, "Required", "Required"]


def test_a_control_needs_its_extension(mitsuami_app: Callable[..., None]) -> None:
    errors: list[str] = []

    def steps() -> Iterator[None]:
        with pytest.raises(RuntimeError) as caught:
            extras.TextArea()
        errors.append(str(caught.value))
        yield

    mitsuami_app(steps)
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


def test_the_library_lists_its_extensions() -> None:
    found = mi.extensions()
    assert raw.MIMI_ROP_TESTING_EXTENSION_NAME in found
    if os.environ.get("MIMI_EXTENSION_PATH", ""):
        assert found[extras.EXTENSION_NAME] >= 1


def test_an_app_loads_a_plug_in_it_ships() -> None:
    # Where the library doesn't look: a process without MIMI_EXTENSION_PATH
    # has no extras until it loads the plug-in by its path.
    folder = os.environ.get("MIMI_EXTENSION_PATH", "")
    suffix = {"darwin": ".dylib", "win32": ".dll"}.get(sys.platform, ".so")
    plugins = sorted(Path(folder).glob(f"*mitsuami_extras{suffix}")) if folder else []
    if not plugins:
        # A wheel's library has it in its own folder, and loads it by itself.
        pytest.skip("MIMI_EXTENSION_PATH names no extras plug-in to load by hand")
    script = (
        "import sys, mitsuami as mi\n"
        "before = 'MIMI_ROP_extras' in mi.extensions()\n"
        "mi.load_extension(sys.argv[1])\n"
        "mi.load_extension(sys.argv[1])  # again: nothing\n"
        "print(before, 'MIMI_ROP_extras' in mi.extensions())\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "MIMI_EXTENSION_PATH"}
    done = subprocess.run(
        [sys.executable, "-c", script, str(plugins[0])],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.split() == ["False", "True"]


def test_a_plug_in_that_isnt_there_raises(tmp_path: Path) -> None:
    with pytest.raises(mi.MitsuamiError) as raised:
        mi.load_extension(tmp_path / "nothing.so")
    assert raised.value.result == mi.Result.ERROR_FILE_ACCESS_ERROR


def test_a_plug_in_is_loaded_by_its_absolute_path_only() -> None:
    with pytest.raises(mi.MitsuamiError) as raised:
        mi.load_extension("nothing.so")
    assert raised.value.result == mi.Result.ERROR_VALIDATION_FAILURE
