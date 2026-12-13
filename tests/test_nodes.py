"""Members beyond properties: scroll views, frames, windows, names."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import ui

import mitsuami as mi


def test_a_scroll_view_scrolls_its_content() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        rows = [mi.Text(f"Row {i}") for i in range(100)]
        view = mi.ScrollView(*rows, height=100)
        mi.Window("Test", mi.Column(view), size=(200, 120))
        seen.append(view.content.children == tuple(rows))
        yield
        view.scroll_to((0, 300))
        yield
        seen.append(view.scroll_offset.y)

    ui.run_steps(steps)
    assert seen == [True, 300.0]


def test_window_members() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        label = mi.Text("Hello")
        window = mi.Window("Test", mi.Column(label), size=(200, 120))
        window.min_size = (100, 50)
        label.debug_name = "greeting"
        yield
        seen.extend(
            [
                window.content_size,
                window.min_size,
                label.debug_name,
                label.frame.width > 0,
                repr(label),
            ]
        )

    ui.run_steps(steps)
    assert seen[:4] == [mi.Size(200, 120), mi.Size(100, 50), "greeting", True]


def test_members_are_only_where_their_call_takes_them() -> None:
    # The registry says which kinds each call takes: a text holds no
    # children and can't scroll, a scroll view can.
    assert not hasattr(mi.Text, "add")
    assert not hasattr(mi.Text, "scroll_to")
    assert hasattr(mi.ScrollView, "scroll_to")
    assert hasattr(mi.Column, "add")
    assert hasattr(mi.Slider, "set_range")


def test_a_slider_takes_its_range() -> None:
    seen: list[float] = []

    def steps() -> Iterator[None]:
        slider = mi.Slider(a11y_label="Volume")
        slider.set_range(0, 10, 1)
        slider.value = 4
        mi.Window("Test", mi.Column(slider), size=(200, 120))
        seen.append(slider.value)
        with pytest.raises(mi.MitsuamiError):
            slider.set_range(10, 0)
        yield

    ui.run_steps(steps)
    assert seen == [4.0]
