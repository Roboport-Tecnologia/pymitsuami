"""Members beyond properties: scroll views, frames, windows, names."""

from __future__ import annotations

import ctypes
import ctypes.util
from collections.abc import Iterator

import pytest

import mitsuami as mi
import ui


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


def test_a_node_hears_when_it_is_put_in_a_window() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        label = mi.Text("Hello")
        page = mi.Column(mi.Row(label))
        label.window_changed.connect(lambda w: seen.append(("label", w)))
        page.window_changed.connect(lambda w: seen.append(("page", w)))
        holder = mi.Column()
        # Not in a window yet: nothing heard.
        holder.add(page)
        seen.append("built")
        window = mi.Window("Test", holder, size=(200, 120))
        seen.append(window)
        # Moved within the window: nothing heard either.
        other = mi.Column()
        holder.add(other)
        other.add(page)
        seen.append("moved")
        # Out of any window: None.
        mi.Column(page)
        yield
        window.destroy()

    ui.run_steps(steps)
    window = seen[3]
    assert seen == [
        "built",
        ("page", window),
        ("label", window),
        window,
        "moved",
        ("page", None),
        ("label", None),
    ]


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


def test_a_native_tweak_runs_on_the_native_object() -> None:
    seen: list[object] = []
    gtk = ctypes.CDLL(ctypes.util.find_library("gtk-4") or "libgtk-4.so.1")
    gtk.gtk_widget_add_css_class.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    gtk.gtk_widget_has_css_class.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    gtk.gtk_widget_has_css_class.restype = ctypes.c_int
    widgets: list[int] = []

    def tweak(widget: int) -> None:
        widgets.append(widget)
        gtk.gtk_widget_add_css_class(widget, b"circular")

    def steps() -> Iterator[None]:
        button = mi.Button("Round")
        # Another toolkit's tweak does nothing here.
        button.set_native_tweak(mi.Toolkit.APPKIT, lambda _: seen.append("AppKit"))
        button.set_native_tweak(mi.Toolkit.GTK, tweak)
        mi.Window("Test", mi.Column(button), size=(200, 0))
        yield
        seen.append(bool(widgets))
        seen.append(bool(gtk.gtk_widget_has_css_class(widgets[-1], b"circular")))

    if mi.toolkit() != mi.Toolkit.GTK:
        pytest.skip("the tweak here is GTK's")
    ui.run_steps(steps, extensions=[mi.native_extension()])
    assert seen == [True, True]


def test_a_native_tweak_needs_its_extension() -> None:
    errors: list[str] = []

    def steps() -> Iterator[None]:
        with pytest.raises(RuntimeError) as caught:
            mi.Button("Round").set_native_tweak(mi.toolkit(), lambda _: None)
        errors.append(str(caught.value))
        yield

    ui.run_steps(steps)
    assert errors == [
        f"a native tweak needs {mi.native_extension()}: enable it in "
        "run(extensions=[mi.native_extension()])"
    ]
