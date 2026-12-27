"""Members beyond properties: scroll views, frames, windows, names."""

from __future__ import annotations

import ctypes
import ctypes.util
import gc
import os
from collections.abc import Callable, Iterator

import pytest

import mitsuami as mi
from mitsuami import raw
from mitsuami import testing as t
from mitsuami.raw import lib


def test_a_scroll_view_scrolls_its_content(mitsuami_app: Callable[..., None]) -> None:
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

    mitsuami_app(steps)
    assert seen == [True, 300.0]


def test_window_members(mitsuami_app: Callable[..., None]) -> None:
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

    mitsuami_app(steps)
    assert seen[:4] == [mi.Size(200, 120), mi.Size(100, 50), "greeting", True]


@pytest.mark.skipif(
    os.environ.get("GDK_BACKEND") == "wayland",
    reason="the tests' compositor, sway, tiles windows: none gets the size it asks",
)
def test_content_beside_a_sidebar_gets_the_width_asked_for(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        content = mi.Column(mi.Text("Content"))
        window = mi.Window("Test", content, size=(600, 300))
        window.add(
            mi.Sidebar(sections=[mi.SidebarSection("Places", [mi.SidebarItem("Home")])])
        )
        yield from t.until(lambda: content.frame.width > 0)
        yield
        # Before it is laid out, a window's size is only what was asked for:
        # the content's frame says what it got.
        before = content.frame.width
        window.content_size = (650, 300)
        yield from t.until(lambda: content.frame.width != before)
        # Some ticks more, for a size on the way to the last.
        yield from t.until(lambda: False, ticks=5)
        seen.extend([content.frame.width, window.content_size.width])

    mitsuami_app(steps)
    assert seen == [650, 650]


def test_text_is_measured_again_as_its_style_changes(
    mitsuami_app: Callable[..., None],
) -> None:
    # Narrow letters, much wider in monospace. The toolkit may apply the
    # style a frame later, so the new width is waited for.
    letters = "i" * 20
    seen: list[object] = []

    def steps() -> Iterator[None]:
        changed = mi.Text(letters)
        always = mi.Text(letters, text_style=mi.TextStyle.MONOSPACE)
        mi.Window("Test", mi.Column(mi.Row(changed), mi.Row(always)), size=(400, 200))
        yield from t.until(lambda: always.frame.width > 0)
        seen.append(changed.frame.width < always.frame.width)
        changed.text_style = mi.TextStyle.MONOSPACE
        yield from t.until(lambda: changed.frame.width == always.frame.width)
        seen.append(changed.frame.width == always.frame.width)

    mitsuami_app(steps)
    assert seen == [True, True]


def test_a_frame_is_from_the_parent_and_a_visible_rect_from_the_window(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        inner = mi.Text("Inner")
        box = mi.Column(inner)
        mi.Window("Test", mi.Column(mi.Text("Above"), box), size=(300, 200))
        yield from t.until(lambda: box.frame.y > 0 and inner.frame.height > 0)
        seen.extend([inner.frame.y, inner.visible_rect.y == box.frame.y])

    mitsuami_app(steps)
    assert seen == [0, True]


def test_nothing_shows_of_a_tab_page_not_chosen(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        shown, later = mi.Text("Shown"), mi.Text("Later")
        tabs = mi.Tabs(
            mi.Column(shown), mi.Column(later), tab_titles=["One", "Two"], selected=0
        )
        mi.Window("Test", mi.Column(tabs), size=(400, 300))
        yield from t.until(lambda: shown.visible_rect.width > 0)
        seen.append(shown.visible_rect.width > 0)
        seen.append((later.visible_rect.width, later.visible_rect.height))

    mitsuami_app(steps)
    assert seen == [True, (0, 0)]


def test_a_node_hears_when_it_is_put_in_a_window(
    mitsuami_app: Callable[..., None],
) -> None:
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

    mitsuami_app(steps)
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


def test_a_handler_disconnected_after_destruction_counts_once(
    mitsuami_app: Callable[..., None],
) -> None:
    # A node's window_changed handlers are counted once: disconnected after
    # the node's destruction, they don't stop another node hearing.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        gone = mi.Text("Gone")
        holder = mi.Column(gone)
        window = mi.Window("Test", holder, size=(200, 120))
        signal = gone.window_changed

        def handler(w: mi.Node | None) -> None:
            pass

        signal.connect(handler)
        gone.destroy()
        yield
        signal.disconnect(handler)
        label = mi.Text("Heard")
        label.window_changed.connect(lambda w: seen.append(w is window))
        holder.add(label)

    mitsuami_app(steps)
    assert seen == [True]


def test_members_are_only_where_their_call_takes_them() -> None:
    # The registry says which kinds each call takes: a text holds no
    # children and can't scroll, a scroll view can.
    assert not hasattr(mi.Text, "add")
    assert not hasattr(mi.Text, "scroll_to")
    assert hasattr(mi.ScrollView, "scroll_to")
    assert hasattr(mi.Column, "add")
    assert hasattr(mi.Slider, "set_range")


def test_a_slider_takes_its_range(mitsuami_app: Callable[..., None]) -> None:
    seen: list[float] = []

    def steps() -> Iterator[None]:
        slider = mi.Slider(a11y_label="Volume")
        slider.set_range(0, 10, 1)
        slider.value = 4
        mi.Window("Test", mi.Column(slider), size=(200, 120))
        seen.append(slider.value)
        with pytest.raises(mi.MitsuamiError):
            slider.set_range(10, 0)
        # Either way round, the value stays in the range: 50, then 0 to 10,
        # reads 10 back; so does 50 set into it.
        number = mi.NumberInput(a11y_label="Count", value=50)
        number.set_range(0, 10, 1)
        seen.append(number.value)
        slider.value = 50
        seen.append(slider.value)
        yield

    mitsuami_app(steps)
    assert seen == [4.0, 10.0, 10.0]


def test_a_native_tweak_runs_on_the_native_object(
    mitsuami_app: Callable[..., None],
) -> None:
    if mi.toolkit() != mi.Toolkit.GTK:
        pytest.skip("the tweak here is GTK's")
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

    mitsuami_app(steps, extensions=mi.native_extensions())
    assert seen == [True, True]


def test_a_native_tweak_needs_its_extension(mitsuami_app: Callable[..., None]) -> None:
    errors: list[str] = []

    def steps() -> Iterator[None]:
        with pytest.raises(RuntimeError) as caught:
            mi.Button("Round").set_native_tweak(mi.toolkit(), lambda _: None)
        errors.append(str(caught.value))
        yield

    mitsuami_app(steps)
    native = mi._native._natives()[mi.toolkit()].extension
    assert errors == [
        f"a native tweak needs {native}: enable it in "
        "run(extensions=[*mi.native_extensions()])"
    ]


def test_the_native_extensions_have_the_running_toolkits() -> None:
    # A library built with one toolkit lists its native extension; one with
    # both of Linux's (gtk-kde) lists the two, the running one's among them.
    names = {
        mi.Toolkit.GTK: raw.MIMI_ROP_GTK_NATIVE_EXTENSION_NAME,
        mi.Toolkit.QT: raw.MIMI_ROP_QT_NATIVE_EXTENSION_NAME,
    }
    if mi.toolkit() not in names:
        pytest.skip("Linux's toolkits only")
    listed = mi.native_extensions()
    assert names[mi.toolkit()] in listed
    assert set(listed) <= set(names.values())


def test_content_moved_elsewhere_is_not_destroyed(
    mitsuami_app: Callable[..., None],
) -> None:
    # Content that left its window is no longer its: setting new content
    # destroys only the window's own.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        moved = mi.Text("Moved")
        window = mi.Window("Test", moved, size=(200, 100))
        other = mi.Column()
        mi.Window("Other", other, size=(200, 100))
        other.add(moved)
        seen.append(window.content)
        window.content = mi.Text("New")
        yield
        seen.extend([moved.is_destroyed, moved.parent is other])

    mitsuami_app(steps)
    assert seen == [None, False, True]


def test_a_node_detached_is_kept_and_put_back(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        label = mi.Text("Moved")
        first = mi.Column(label)
        second = mi.Column()
        window = mi.Window("Test", mi.Column(first, second), size=(200, 100))
        label.window_changed.connect(lambda w: seen.append(("window", w)))
        yield
        label.detach()
        seen.extend([label.parent, first.children, label.is_destroyed])
        yield
        seen.append(len(t.by_text(window, "Moved")))
        second.add(label)
        yield
        seen.extend(
            [
                label.parent is second,
                len(t.by_text(window, "Moved")),
            ]
        )
        seen.append(window)

    mitsuami_app(steps)
    window = seen[-1]
    assert seen[:-1] == [
        ("window", None),
        None,
        (),
        False,
        0,
        ("window", window),
        True,
        1,
    ]


def test_a_layout_reads_back_from_the_library(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        cell = mi.Text("Cell", grid_column=2)
        grid = mi.Grid(
            cell,
            columns=[100, mi.Track.fr()],
            padding=mi.Spacing.LG,
            gap=mi.Spacing.SM,
            grow=1,
        )
        mi.Window("Test", grid, size=(300, 100))
        seen.extend(
            [
                grid.grid_columns,
                grid.grid_rows,
                grid.padding,
                grid.gap,
                grid.grow,
                cell.grid_column,
            ]
        )
        yield

    mitsuami_app(steps)
    assert seen == [
        (mi.Track.of(100), mi.Track.fr()),
        (),
        mi.Edges.all(mi.Spacing.LG),
        mi.Length.of(mi.Spacing.SM),
        1.0,
        mi.GridPlacement(2, 1),
    ]


def test_a_loose_node_nothing_references_is_destroyed(
    mitsuami_app: Callable[..., None],
) -> None:
    # A node in no tree is the app's to hold: dropped, it's destroyed, and
    # what's in it with it. One the app keeps, or puts back, lives on.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        dropped_child = mi.Text("Dropped child")
        dropped = mi.Column(dropped_child)
        kept = mi.Text("Kept")
        holder = mi.Column(dropped, kept)
        window = mi.Window("Test", mi.Column(holder), size=(200, 100))
        never = mi.Text("Never attached")
        handles = [dropped.handle, dropped_child.handle, kept.handle, never.handle]
        yield
        dropped.detach()
        kept.detach()
        del dropped, dropped_child, never
        gc.collect()
        yield
        yield
        seen.append([bool(lib.mimiIsNodeValid(h)) for h in handles])
        holder.add(kept)
        gc.collect()
        yield
        seen.append(len(t.by_text(window, "Kept")))

    mitsuami_app(steps)
    assert seen == [[False, False, True, False], 1]


def test_a_loose_node_with_a_live_menu_is_destroyed(
    mitsuami_app: Callable[..., None],
) -> None:
    # A menu that follows what it reads holds its node weakly: dropped, the
    # node goes as one without a menu does.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Column(mi.Text("Here")), size=(200, 100))
        node = mi.Text("Loose")
        node.context_menu = [mi.MenuItem(lambda: "Live")]
        handle = node.handle
        yield
        del node
        gc.collect()
        yield
        yield
        seen.append(bool(lib.mimiIsNodeValid(handle)))

    mitsuami_app(steps)
    assert seen == [False]


def test_a_loose_node_dropped_after_destroy_hears_destroyed(
    mitsuami_app: Callable[..., None],
) -> None:
    # `destroyed` comes on the next turn: a loose node the app lets go of
    # before then is held until it comes.
    heard: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Here"), size=(200, 100))

        def make() -> None:
            child = mi.Text("Child")
            node = mi.Column(child)
            node.destroyed.connect(lambda: heard.append("node"))
            child.destroyed.connect(lambda: heard.append("child"))
            node.destroy()

        make()
        gc.collect()
        yield
        yield

    mitsuami_app(steps)
    assert sorted(heard) == ["child", "node"]


def test_a_lists_rows_outlive_a_collection(mitsuami_app: Callable[..., None]) -> None:
    # A row's container is the library's: the row's nodes stay, though only
    # the library holds them.
    seen: list[int] = []

    def steps() -> Iterator[None]:
        view = mi.ListView(["Ada", "Grace"], build=mi.Text, height=120)
        window = mi.Window("Test", mi.Column(view), size=(200, 160))
        yield
        yield from t.until(lambda: t.by_text(window, "Grace"))
        gc.collect()
        yield
        seen.append(len(t.by_text(window, "Grace")))

    mitsuami_app(steps)
    assert seen == [1]


def test_a_rows_handlers_outlive_a_collection(
    mitsuami_app: Callable[..., None],
) -> None:
    # The row's container has no parent while the row is built: it's the
    # library's, so a collection leaves the row's nodes and handlers.
    clicks: list[str] = []
    seen: list[list[str]] = []

    def build(name: str) -> mi.Node:
        button = mi.Button(name)
        button.clicked.connect(lambda: clicks.append(name))
        return button

    def steps() -> Iterator[None]:
        view = mi.ListView(["Ada", "Grace"], build=build, height=120)
        window = mi.Window("Test", mi.Column(view), size=(200, 160))
        yield from t.until(lambda: t.by_text(window, "Grace"))
        gc.collect()
        yield
        t.activate(t.one(t.by_text(window, "Grace")))
        yield
        seen.append(clicks)

    mitsuami_app(steps)
    assert seen == [["Grace"]]


def test_a_reversed_direction_and_hidden_read_back(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        row = mi.Row(mi.Text("First"), mi.Text("Second"))
        hidden = mi.Text("Hidden", hidden=True)
        mi.Window("Test", mi.Column(row, hidden), size=(200, 100))
        row.direction = mi.LayoutDirection.ROW_REVERSE
        seen.extend([row.direction, hidden.hidden])
        yield

    mitsuami_app(steps)
    assert seen == [mi.LayoutDirection.ROW_REVERSE, True]


def test_a_layout_member_is_read_while_its_struct_is_held(
    mitsuami_app: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    # A struct's member is cffi's view of it, which doesn't keep it: read from
    # a struct let go of, it's whatever took its memory. Something does here.
    seen: list[object] = []
    read_length, read_placement = mi.Length._from_c, mi.GridPlacement._from_c

    def reuse() -> None:
        for _ in range(2000):
            raw.ffi.new("MimiLayoutInfo *")

    def length(c: object) -> mi.Length:
        reuse()
        return read_length(c)

    def placement(c: object) -> mi.GridPlacement:
        reuse()
        return read_placement(c)

    def steps() -> Iterator[None]:
        box = mi.Column(gap=7, padding=3, grid_row=mi.GridPlacement(2, 3))
        mi.Window("Test", box, size=(200, 100))
        yield
        monkeypatch.setattr(mi.Length, "_from_c", length)
        monkeypatch.setattr(mi.GridPlacement, "_from_c", placement)
        seen.extend([box.gap, box.padding.start, box.grid_row])

    mitsuami_app(steps)
    assert seen == [mi.Length.of(7), mi.Length.of(3), mi.GridPlacement(2, 3)]


def test_new_layout_members_read_back(mitsuami_app: Callable[..., None]) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        grid = mi.Grid(
            mi.Text("A"),
            columns=[mi.Track.min_content(), mi.Track.fr()],
            align_content=mi.Justify.CENTER,
        )
        block = mi.Column(
            mi.Text("B"), display=mi.Display.BLOCK, width=mi.Length.vw(50)
        )
        view = mi.ScrollView(mi.Text("C"), height=40)
        mi.Window("Test", mi.Column(grid, block, view), size=(300, 200))
        view.axes = mi.ScrollAxes.BOTH
        seen.extend(
            [
                grid.grid_columns[0],
                grid.align_content,
                block.display,
                block.width,
                view.axes,
            ]
        )
        yield

    mitsuami_app(steps)
    assert seen == [
        mi.Track.min_content(),
        mi.Justify.CENTER,
        mi.Display.BLOCK,
        mi.Length.vw(50),
        mi.ScrollAxes.BOTH,
    ]


def test_a_fragments_children_are_its_parents(
    mitsuami_app: Callable[..., None],
) -> None:
    # A part shown or not, as a binding's control flow keeps it: the
    # fragment's children are laid out among its parent's, in its place.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        part = mi.Fragment(mi.Text("Inside one"))
        row = mi.Row(mi.Text("Before"), part, mi.Text("After"))
        window = mi.Window("Test", mi.Column(row), size=(300, 100))
        yield

        def shown(text: str) -> int:
            return len(t.by_text(window, text))

        seen.append(shown("Inside one"))
        part.add(mi.Text("Inside two"))
        yield
        seen.append(shown("Inside two"))
        part.clear()
        yield
        seen.extend([shown("Inside one"), shown("Before"), shown("After")])

    mitsuami_app(steps)
    assert seen == [1, 1, 0, 1, 1]


def test_the_instance_clock_runs(mitsuami_app: Callable[..., None]) -> None:
    seen: list[float] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        seen.append(mi.instance_time())
        yield
        yield
        seen.append(mi.instance_time())

    mitsuami_app(steps)
    assert 0 <= seen[0] < seen[1]


def test_a_search_fields_suggestions_read_back(
    mitsuami_app: Callable[..., None],
) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        field = mi.SearchInput(
            a11y_label="Fruit", suggestions=["Apple", ("Banana", "Yellow")]
        )
        mi.Window("Test", mi.Column(field), size=(200, 100))
        seen.append(field.suggestions)
        field.suggestions = []
        seen.append(field.suggestions)
        yield

    mitsuami_app(steps)
    assert seen == [("Apple", ("Banana", "Yellow")), ()]


def test_set_children_gives_exactly_those(mitsuami_app: Callable[..., None]) -> None:
    # One call: children reordered, one moved in from elsewhere, and one
    # left out kept in no tree, the app's to put back.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        a, b, c = mi.Text("A"), mi.Text("B"), mi.Text("C")
        moved = mi.Text("Moved")
        holder = mi.Column(a, b, c)
        other = mi.Column(moved)
        window = mi.Window("Test", mi.Column(holder, other), size=(200, 160))
        holder.set_children(c, moved, a)
        seen.append(holder.children == (c, moved, a))
        seen.extend([b.parent, b.is_destroyed, other.children])
        yield
        seen.append(len(t.by_text(window, "B")))
        holder.add(b)
        yield
        seen.append(len(t.by_text(window, "B")))

    mitsuami_app(steps)
    assert seen == [True, None, False, (), 0, 1]


def test_clear_destroys_every_child(mitsuami_app: Callable[..., None]) -> None:
    heard: list[str] = []
    seen: list[object] = []

    def steps() -> Iterator[None]:
        children = [mi.Text(f"Row {i}") for i in range(50)]
        for child in children[:2]:
            child.destroyed.connect(lambda: heard.append("gone"))
        holder = mi.Column(*children)
        window = mi.Window("Test", mi.Column(holder), size=(200, 160))
        yield
        holder.clear()
        seen.extend([holder.children, all(c.is_destroyed for c in children)])
        yield
        seen.append(len(t.by_text(window, "Row 1")))

    mitsuami_app(steps)
    assert seen == [(), True, 0]
    assert heard == ["gone", "gone"]


def test_every_toolkit_has_its_native_extension() -> None:
    # The pairing is the registry's prose: a toolkit the enum gains needs
    # its entry, or its tweaks can't run.
    assert set(mi._native._natives()) == set(mi.Toolkit)
