"""What belongs to the app as a whole: language, translations, the tray,
the platform's metrics."""

from __future__ import annotations

import zlib
from collections.abc import Iterator
from pathlib import Path

import pytest

import mitsuami as mi
import ui
from mitsuami import raw

LOCALES = {
    "en": "greeting = Hello, { $name }!\n",
    "pt-BR": "greeting = Olá, { $name }!\n",
}

# Fluent isolates an argument with Unicode's FSI and PDI.
ADA = "⁨Ada⁩"


def test_translations_follow_the_language() -> None:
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

    ui.run_steps(steps)
    assert texts == [f"Hello, {ADA}!", "pt-BR", f"Olá, {ADA}!", "no-such-message"]
    assert changes[-1] == "pt-BR"


def test_translations_that_dont_parse_are_refused() -> None:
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

    ui.run_steps(steps)
    assert results == [mi.Result.ERROR_VALIDATION_FAILURE] * 2


def test_the_platform_and_the_screen() -> None:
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

    ui.run_steps(steps)
    assert seen == [True, True, True, True, True, True]


def test_a_sidebars_sections() -> None:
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
        ui.by_role(window, raw.MIMI_A11Y_ROLE_LIST_ITEM, "Trash")
        seen.append(len(sidebar.sections[0].items))

    ui.run_steps(steps)
    assert seen == [2]


def test_the_tray(tmp_path: Path) -> None:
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

    ui.run_steps(steps)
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


def test_a_sidebar_items_menus_and_its_own_run_their_actions() -> None:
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
        ui.act(sidebar.handle, raw.MIMI_A11Y_ACTION_SIDEBAR_ITEM_MENU_ITEM_ROP, 2)
        # The sidebar's own menu, apart from its items': its Sidebar is 1.
        ui.act(sidebar.handle, raw.MIMI_A11Y_ACTION_CONTEXT_MENU_ITEM_ROP, 1)
        yield

    ui.run_steps(steps)
    assert chosen == ["trash", "sidebar"]


def test_a_folded_sidebars_items_menus_run_their_actions() -> None:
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
        ui.act(sidebar.handle, raw.MIMI_A11Y_ACTION_SIDEBAR_ITEM_MENU_ITEM_ROP, 2)
        ui.act(sidebar.handle, raw.MIMI_A11Y_ACTION_SIDEBAR_ITEM_MENU_ITEM_ROP, 1)
        yield

    ui.run_steps(steps)
    assert chosen == ["trash", "home"]
