"""What belongs to the app as a whole: language, translations, the tray,
the platform's metrics."""

from __future__ import annotations

from collections.abc import Iterator

import ui

import mitsuami as mi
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


def test_the_platform_and_the_screen() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("Test", size=(200, 100))
        yield
        metrics = mi.platform_metrics()
        seen.extend([metrics.body_size > 0, metrics.scale_factor > 0])
        area = mi.work_area(window)
        seen.append(area.width > 0 and area.height > 0)

    ui.run_steps(steps)
    assert seen == [True, True, True]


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


def test_the_tray() -> None:
    seen: list[object] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        mi.set_tray(title="Test", tooltip="A test", menu=[mi.MenuItem("Quit", mi.exit)])
        yield
        seen.append(isinstance(mi.tray_shown(), bool))
        mi.remove_tray()

    ui.run_steps(steps)
    assert seen == [True]
