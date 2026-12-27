"""What belongs to the app as a whole: language, translations, the tray,
the platform's metrics."""

from __future__ import annotations

import datetime
import os
import re
import subprocess
import sys
import threading
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import mitsuami as mi
from mitsuami import raw
from mitsuami import testing as t
from mitsuami._core import NodeCore
from mitsuami._errors import check

LOCALES = {
    "en": "greeting = Hello, { $name }!\n",
    "pt-BR": "greeting = Olá, { $name }!\n",
}

# Fluent isolates an argument with Unicode's FSI and PDI.
ADA = "⁨Ada⁩"


def test_translations_follow_the_language(mitsuami_app: Callable[..., None]) -> None:
    texts: list[str] = []
    changes: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        mi.set_locales(LOCALES, fallback="en")
        mi.language_changed.connect(changes.append)
        mi.set_language("en")
        texts.append(mi.translate("greeting", name="Ada"))
        mi.set_language("pt-BR")
        yield
        texts.extend([mi.language(), mi.translate("greeting", name="Ada")])
        texts.append(mi.translate("no-such-message"))

    mitsuami_app(steps)
    assert texts == [f"Hello, {ADA}!", "pt-BR", f"Olá, {ADA}!", "no-such-message"]
    assert changes[-1] == "pt-BR"


def digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def test_numbers_are_written_as_the_region_writes_them(
    mitsuami_app: Callable[..., None],
) -> None:
    # The separators are the region's, so what's checked is the digits,
    # and that a message writes a number as format_number does.
    written: dict[str, str] = {}
    refused: list[mi.Result] = []
    f = mi.format_number

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        mi.set_locales({"en": "n = { $x }\n"})
        written.update(
            plain=f(1234567.5),
            message=mi.translate("n", x=1234567.5),
            ungrouped=f(1234567.5, use_grouping=False),
            two=f(1.5, minimum_fraction_digits=2),
            one=f(1.23456, maximum_fraction_digits=1),
            significant=f(123456, maximum_significant_digits=2),
            percent=f(0.256, style=mi.NumberStyle.PERCENT),
            code=f(9.5, currency="EUR", currency_display=mi.CurrencyDisplay.CODE),
        )
        for wrong in [
            lambda: f(1, minimum_integer_digits=0),
            lambda: f(1, maximum_fraction_digits=101),
            lambda: f(1, style=mi.NumberStyle.CURRENCY),  # Which currency?
        ]:
            with pytest.raises(mi.MitsuamiError) as raised:
                wrong()
            refused.append(raised.value.result)
        yield

    mitsuami_app(steps)
    # A message that's one placeable isn't isolated (FSI, PDI).
    assert written["message"] == written["plain"]
    assert digits(written["plain"]) == digits(written["ungrouped"]) == "12345675"
    # Ungrouped, only the decimal separator; grouped, the region's, if any
    # (C's has none).
    assert len(written["ungrouped"]) == 9 <= len(written["plain"])
    assert digits(written["two"]) == "150"
    assert digits(written["one"]) == "12"
    assert digits(written["significant"]) == "120000"
    assert digits(written["percent"]) == "26"
    assert "%" in written["percent"]
    assert digits(written["code"]) == "950"
    assert "EUR" in written["code"]
    assert refused == [mi.Result.ERROR_VALIDATION_FAILURE] * 3


def test_a_number_is_padded_to_its_least_integer_digits(
    mitsuami_app: Callable[..., None],
) -> None:
    written: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        written.append(mi.format_number(3, minimum_integer_digits=3))
        yield

    mitsuami_app(steps)
    assert written == ["003"]


def test_dates_are_written_as_the_region_writes_them(
    mitsuami_app: Callable[..., None],
) -> None:
    when = datetime.datetime(2026, 9, 29, 15, 4, tzinfo=datetime.UTC)
    written: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        mi.set_locales({"en": "d = { DATETIME($when) }\n"})
        written.extend(
            [
                mi.format_datetime(when),
                mi.format_datetime(when.timestamp()),
                mi.translate("d", when=when),
                mi.format_datetime(when, date_style=mi.DateTimeStyle.SHORT),
                mi.format_datetime(when, time_style=mi.DateTimeStyle.SHORT),
            ]
        )
        yield

    mitsuami_app(steps)
    plain, seconds, message, short, time = written
    # Neither style: the date, short, as a message's DATETIME() writes it.
    assert plain == seconds == short
    assert message == plain
    assert "26" in plain
    assert "29" in plain
    assert time != plain
    assert "2026" not in time


def test_an_argument_with_no_value(mitsuami_app: Callable[..., None]) -> None:
    texts: list[str] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        mi.set_locales(
            {"en": "pick = { $x ->\n [one] one\n *[other] other\n}\nshow = [{ $x }]\n"}
        )
        texts.extend([mi.translate("pick", x=None), mi.translate("show", x=None)])
        yield

    mitsuami_app(steps)
    # The default variant, and an empty placeable.
    assert texts == ["other", "[\u2068\u2069]"]


def test_translations_that_dont_parse_are_refused(
    mitsuami_app: Callable[..., None],
) -> None:
    results: list[mi.Result] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        for locales, fallback in [
            ({"en": "greeting = { $name\n"}, None),
            (LOCALES, "not a language"),
        ]:
            with pytest.raises(mi.MitsuamiError) as raised:
                mi.set_locales(locales, fallback=fallback)
            results.append(raised.value.result)
        yield

    mitsuami_app(steps)
    assert results == [mi.Result.ERROR_VALIDATION_FAILURE] * 2


def test_the_platform_and_the_screen(mitsuami_app: Callable[..., None]) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", size=(200, 100))
        yield
        metrics = mi.platform_metrics()
        seen.extend([metrics.body_size > 0, metrics.scale_factor > 0])
        # The spacing scale grows, and a text area's insets are the call's.
        seen.append(0 < metrics.spacing_xs < metrics.spacing_md < metrics.spacing_xl)
        seen.append(metrics.text_area_insets == mi.text_area_insets())
        seen.append(metrics.split_divider > 0)
        area = mi.work_area(window)
        seen.append(area.width > 0 and area.height > 0)

    mitsuami_app(steps)
    assert seen == [True, True, True, True, True, True]


def test_a_sidebars_sections(mitsuami_app: Callable[..., None]) -> None:
    seen: list[int] = []

    def steps() -> Iterator[None]:
        sidebar = mi.Sidebar(
            sections=[
                mi.SidebarSection(
                    "Places",
                    [
                        mi.SidebarItem("Home", "go-home-symbolic"),
                        mi.SidebarItem("Trash"),
                    ],
                )
            ],
        )
        # A sidebar goes in its window, beside the content.
        window = mi.Window("Test", mi.Column(mi.Text("Content")), size=(300, 200))
        window.add(sidebar)
        yield
        # An item is a LIST_ITEM to assistive technology, named by its title.
        t.one(t.by_role(window, mi.A11yRole.LIST_ITEM, "Trash"))
        seen.append(len(sidebar.sections[0].items))

    mitsuami_app(steps)
    assert seen == [2]


def test_the_tray(mitsuami_app: Callable[..., None], tmp_path: Path) -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        mi.set_tray(title="Test", tooltip="A test", menu=[mi.MenuItem("Quit", mi.exit)])
        yield
        seen.append(isinstance(mi.tray_shown(), bool))
        # An icon as the app embeds it: a PNG's bytes, and a dark one.
        mi.set_tray(title="Test", icon_data=PIXEL, dark_icon_data=PIXEL)
        yield
        # Or files, as paths in the platform's encoding.
        icon = tmp_path / "icon.png"
        icon.write_bytes(PIXEL)
        mi.set_tray(title="Test", icon_file=icon, dark_icon_file=icon)
        yield
        mi.remove_tray()

    mitsuami_app(steps)
    assert seen == [True]


def _png_pixel() -> bytes:
    """A one-pixel PNG, made here rather than kept as a file."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        crc = zlib.crc32(body).to_bytes(4, "big")
        return len(data).to_bytes(4, "big") + body + crc

    header = (1).to_bytes(4, "big") * 2 + bytes([8, 6, 0, 0, 0])
    pixels = zlib.compress(b"\x00\xff\x80\x00\xff")
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


PIXEL = _png_pixel()


def test_a_sidebar_items_menus_and_its_own_run_their_actions(
    mitsuami_app: Callable[..., None],
) -> None:
    if mi.toolkit() == mi.Toolkit.QT:
        pytest.skip(
            "Kirigami's sidebar has no context menu of its own, as KDE's "
            "sidebars have none: CONTEXT_MENU_ITEM_ROP is unsupported there"
        )
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        sidebar = mi.Sidebar(
            sections=[
                mi.SidebarSection(
                    "Places",
                    [
                        mi.SidebarItem(
                            "Home",
                            menu=[mi.MenuItem("Open", lambda: chosen.append("home"))],
                        ),
                        mi.SidebarItem(
                            "Trash",
                            menu=[mi.MenuItem("Empty", lambda: chosen.append("trash"))],
                        ),
                    ],
                )
            ],
        )
        # The sidebar's own context menu: its ids are apart from the items'.
        sidebar.set_menu([mi.MenuItem("Sidebar", lambda: chosen.append("sidebar"))])
        window = mi.Window("Test", mi.Column(mi.Text("Content")), size=(300, 200))
        window.add(sidebar)
        yield
        # The items' menus' ids run on across items: Trash's Empty is 2.
        _act_by_id(sidebar, raw.MIMI_A11Y_ACTION_SIDEBAR_ITEM_MENU_ITEM_ROP, 2)
        # The sidebar's own menu, apart from its items': its Sidebar is 1.
        _act_by_id(sidebar, raw.MIMI_A11Y_ACTION_CONTEXT_MENU_ITEM_ROP, 1)
        yield

    mitsuami_app(steps)
    assert chosen == ["trash", "sidebar"]


def test_a_folded_sidebars_items_menus_run_their_actions(
    mitsuami_app: Callable[..., None],
) -> None:
    # Apart from the test above, so Qt runs it. The window is narrow, so the
    # sidebar is folded: its items' menus are chosen all the same.
    chosen: list[str] = []

    def steps() -> Iterator[None]:
        sidebar = mi.Sidebar(
            sections=[
                mi.SidebarSection(
                    "Places",
                    [
                        mi.SidebarItem(
                            "Home",
                            menu=[mi.MenuItem("Open", lambda: chosen.append("home"))],
                        ),
                        mi.SidebarItem(
                            "Trash",
                            menu=[mi.MenuItem("Empty", lambda: chosen.append("trash"))],
                        ),
                    ],
                )
            ],
        )
        window = mi.Window("Test", mi.Column(mi.Text("Content")), size=(300, 200))
        window.add(sidebar)
        yield
        _act_by_id(sidebar, raw.MIMI_A11Y_ACTION_SIDEBAR_ITEM_MENU_ITEM_ROP, 2)
        _act_by_id(sidebar, raw.MIMI_A11Y_ACTION_SIDEBAR_ITEM_MENU_ITEM_ROP, 1)
        yield

    mitsuami_app(steps)
    assert chosen == ["trash", "home"]


def test_a_one_shot_timer_is_let_go_once_it_fires(
    mitsuami_app: Callable[..., None],
) -> None:
    # A one-shot timer stops as it fires, but the library holds it until
    # it's destroyed: firing destroys it.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Timers"), size=(200, 100))
        fired: list[bool] = []
        timer = mi.after(0.001, lambda: fired.append(True))
        yield from t.until(lambda: fired)
        data = raw.ffi.new("void **")
        result = raw.lib.mimiGetTimerUserData(timer._timer, data)
        seen.extend([timer.active, result == raw.lib.MIMI_ERROR_HANDLE_INVALID])

    mitsuami_app(steps)
    assert seen == [False, True]


def test_a_timer_cancelled_off_the_apps_thread_goes_on(
    mitsuami_app: Callable[..., None],
) -> None:
    # Cancelling is the app's thread's: elsewhere it raises, and the timer
    # still fires and can be cancelled where it belongs.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Timers"), size=(200, 100))
        ticks: list[bool] = []
        timer = mi.every(0.001, lambda: ticks.append(True))
        errors: list[BaseException] = []

        def cancel() -> None:
            try:
                timer.cancel()
            except RuntimeError as error:
                errors.append(error)

        thread = threading.Thread(target=cancel)
        thread.start()
        thread.join()
        yield
        ticks.clear()
        yield from t.until(lambda: ticks)
        seen.extend([len(errors), timer.active])
        timer.cancel()
        seen.append(timer.active)

    mitsuami_app(steps)
    assert seen == [1, True, False]


def test_a_reopens_arguments_come_as_given_and_its_files_as_paths() -> None:
    # Arguments are text in the platform's encoding, as sys.argv's are:
    # decoded so, never changed. Files are paths.
    # The last isn't UTF-8: any bytes on Unix, a lone surrogate on Windows.
    odd = b"\xed\xa0\x80" if sys.platform == "win32" else b"caf\xe9"
    arguments = [b"--open", b"", b"a//b", b"dir/", odd]
    files = [b"/tmp/a.txt"]
    keep = [raw.ffi.new("char[]", a) for a in [*arguments, *files]]
    # Held here: the event points at them, and doesn't keep them.
    arguments_c = raw.ffi.new("const char *[]", keep[: len(arguments)])
    files_c = raw.ffi.new("const char *[]", keep[len(arguments) :])
    event = raw.ffi.new(
        "MimiEventDataReopened *",
        {
            "type": raw.lib.MIMI_TYPE_EVENT_DATA_REOPENED,
            "argumentCount": len(arguments),
            "arguments": arguments_c,
            "fileCount": len(files),
            "files": files_c,
        },
    )
    read = mi._core.READERS[raw.lib.MIMI_TYPE_EVENT_DATA_REOPENED]
    got_arguments, got_files, working = read(
        raw.ffi.cast("MimiEventDataBaseHeader *", event)
    )
    assert got_arguments == tuple(os.fsdecode(a) for a in arguments)
    assert got_files == (Path("/tmp/a.txt"),)
    assert working is None


def test_invoke_calls_on_the_apps_thread_from_any(
    mitsuami_app: Callable[..., None],
) -> None:
    # From another thread, it waits for the app's: its result or its
    # exception comes back. On the app's thread it's called at once.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Invoke"), size=(200, 100))
        app = threading.get_ident()
        seen.append(mi.invoke(lambda: threading.get_ident() == app).done())

        def fail() -> None:
            raise LookupError("from the app's thread")

        def other() -> None:
            seen.append(mi.invoke(lambda: threading.get_ident() == app).result(5))
            try:
                mi.invoke(fail).result(5)
            except LookupError:
                seen.append("raised")

        thread = threading.Thread(target=other)
        thread.start()
        yield from t.until(lambda: not thread.is_alive())
        thread.join()

    mitsuami_app(steps)
    assert seen == [True, True, "raised"]


_TOOLKIT_BITS = {
    mi.Toolkit.APPKIT: mi.ToolkitFlags.APPKIT,
    mi.Toolkit.WINUI: mi.ToolkitFlags.WINUI,
    mi.Toolkit.GTK: mi.ToolkitFlags.GTK,
    mi.Toolkit.QT: mi.ToolkitFlags.QT,
    mi.Toolkit.WIN32: mi.ToolkitFlags.WIN32,
}


def test_an_app_runs_on_a_toolkit_it_allows() -> None:
    seen: list[object] = []
    running = mi.toolkit()

    def ready() -> None:
        mi.Window("Test", mi.Text("Allowed"), size=(200, 100))
        seen.append(mi.toolkit())
        mi.exit()

    mi.run("com.example.Test", "Test", ready, toolkits=_TOOLKIT_BITS[running])
    assert seen == [running]


def test_an_app_that_leaves_its_only_toolkit_out_doesnt_start() -> None:
    # A library with one toolkit can't run without it.
    if len(mi.native_extensions()) != 1:
        pytest.skip("a library with one toolkit")
    every = sum(_TOOLKIT_BITS.values())
    others = mi.ToolkitFlags(every - _TOOLKIT_BITS[mi.toolkit()])
    with pytest.raises(mi.MitsuamiError) as caught:
        mi.run("com.example.Test", "Test", lambda: None, toolkits=others)
    assert caught.value.result == mi.Result.ERROR_FEATURE_UNSUPPORTED


def test_a_library_with_two_toolkits_runs_the_one_allowed() -> None:
    # gtk-kde: the other toolkit than the one it would choose, allowed
    # alone, is the one it runs, the backend asked for ignored. A process
    # runs one toolkit, so the app runs in a new one.
    linux = {mi.Toolkit.GTK, mi.Toolkit.QT}
    if len(mi.native_extensions()) != 2 or mi.toolkit() not in linux:
        pytest.skip("a gtk-kde library")
    (other,) = linux - {mi.toolkit()}
    if other == mi.Toolkit.GTK and os.environ.get("GDK_BACKEND") != "broadway":
        pytest.skip("GTK needs the private Broadway display: tests/run.sh")
    if other == mi.Toolkit.QT and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        pytest.skip("Qt needs QT_QPA_PLATFORM=offscreen")
    script = f"""
import mitsuami as mi

def ready():
    mi.Window("Test", mi.Text("Allowed"), size=(200, 100))
    print(mi.toolkit().name)
    mi.exit()

mi.run("com.example.Test", "Test", ready, toolkits=mi.ToolkitFlags.{other.name})
"""
    done = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=60
    )
    if "Qt 6 can't load" in done.stderr:
        pytest.skip("Qt isn't installed")
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == [other.name]
    assert "toolkit-ignored" in done.stderr or "MITSUAMI_BACKEND" not in os.environ


def test_created_comes_before_the_loop_and_its_exception_ends_the_run() -> None:
    order: list[str] = []

    def created(instance: object) -> None:
        order.append("created")

    def ready() -> None:
        order.append("ready")
        mi.Window("Test", mi.Text("Created"), size=(200, 100))
        mi.exit()

    mi.run("com.example.Test", "Test", ready, created=created)

    def failing(instance: object) -> None:
        raise LookupError("not now")

    with pytest.raises(LookupError):
        mi.run(
            "com.example.Test", "Test", lambda: order.append("never"), created=failing
        )
    assert order == ["created", "ready"]
    assert not mi._core.running()


def _act_by_id(node: NodeCore, action: int, item_id: int) -> None:
    """A menu's item chosen by its id, as the library numbers it: for the
    tests of those ids, which choosing by title would hide."""
    check(
        raw.mimiPerformA11yActionROP(node.handle, action, item_id, raw.ffi.NULL), "act"
    )
