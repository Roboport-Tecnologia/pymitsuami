"""Localization: mitsuami's examples/l10n/main.rs.

- The app is in the first of your languages it has (English, German,
  Brazilian Portuguese, Arabic or Japanese), else in English. The
  Language select switches it while it runs, as an in-app setting does.
- Plural forms follow each language's rules: the list counts files from
  0 to 7, then 11, which in Arabic takes five of its six forms.
- Dates, times and numbers are the platform's, written as your region
  settings write them, whatever the language.
- Arabic lays the window out right to left, and each control mirrors
  itself the platform's way. On macOS the title bar and menus mirror
  only when the app starts in Arabic.
- mitsuami's own strings (the app menu on macOS, GNOME's and KDE's
  Quit, the alert's OK) are in the app's language: its translations
  give them.

In the showcase, its translations and the language it chose are the whole
app's while it's shown: leaving the page puts them back, and clears the
menu bar it set.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from pathlib import Path

import mitsuami as mi
from showcase.common import page as page_of

LOCALES = Path(__file__).parent.parent / "locales"

# Each language by its own name, as language settings list them.
LANGUAGES = [
    ("en-US", "English"),
    ("de", "Deutsch"),
    ("pt-BR", "Português (Brasil)"),
    ("ar", "العربية"),
    ("ja", "日本語"),
]

tr = mi.translate

# What's shown translated: each sets its text again when the language
# changes, as Rust's `t!` does.
type Retranslate = Callable[[], object]


def language_select(on_change: list[Retranslate]) -> mi.Node:
    label = mi.Text(tr("language"))
    # 0 is the system's.
    select = mi.Select(label=tr("language"))

    def translate() -> None:
        chosen = select.selected
        label.text = tr("language")
        select.label = tr("language")
        select.options = [tr("system-language"), *(name for _, name in LANGUAGES)]
        select.selected = chosen

    @select.selection_changed.connect
    def choose(index: int) -> None:
        mi.set_language(LANGUAGES[index - 1][0] if index > 0 else None)

    translate()
    on_change.append(translate)
    return mi.Row(label, select, gap=mi.Spacing.SM, align_items=mi.Align.CENTER)


def messages(on_change: list[Retranslate]) -> mi.Node:
    name = mi.TextInput("Ada")
    group = mi.Group()
    counts = [*range(8), 11]
    files = [mi.Text() for _ in counts]

    def translate() -> None:
        group.title = tr("greeting", name=name.text)
        name.a11y_label = tr("name")
        name.placeholder = tr("name")
        for text, n in zip(files, counts, strict=True):
            text.text = tr("files", count=n)

    name.text_changed.connect(lambda _: translate())
    translate()
    on_change.append(translate)
    group.add(
        mi.Column(
            name,
            mi.Column(*files, gap=mi.Spacing.XS),
            gap=mi.Spacing.SM,
            align_items=mi.Align.STRETCH,
        )
    )
    return group


def formats(on_change: list[Retranslate]) -> mi.Node:
    now = datetime.datetime.now()
    lines: list[tuple[mi.Text, str, dict[str, mi.TranslationArg]]] = [
        (mi.Text(), "today", {"date": now}),
        (mi.Text(), "now", {"date": now}),
        (mi.Text(), "size", {"bytes": 1_234_567}),
        (mi.Text(), "done", {"fraction": 0.425}),
        (mi.Text(), "price", {"amount": 1234.5}),
    ]

    def translate() -> None:
        for text, id, args in lines:
            text.text = tr(id, **args)

    translate()
    on_change.append(translate)
    return mi.Group(mi.Column(*(t for t, _, _ in lines), gap=mi.Spacing.XS))


def form(on_change: list[Retranslate]) -> mi.Node:
    remember = mi.Checkbox()
    plan = mi.RadioGroup(selected=0)
    save = mi.Button(role=mi.ButtonRole.DEFAULT)

    def translate() -> None:
        chosen = plan.selected
        remember.text = tr("remember")
        plan.label = tr("plan")
        plan.options = [tr("plan-free"), tr("plan-pro")]
        plan.selected = chosen
        save.text = tr("save")

    @save.clicked.connect
    def saved() -> None:
        # No buttons: the alert's OK is mitsuami's, in the app's language.
        mi.show_alert(tr("saved", count=3))

    translate()
    on_change.append(translate)
    return mi.Column(
        remember,
        plan,
        mi.Row(save, justify_content=mi.Justify.END),
        gap=mi.Spacing.SM,
    )


def set_menu() -> None:
    # The About item is titled by the platform's rules, in the app's
    # language.
    mi.set_menu_bar(
        [
            mi.Submenu(
                tr("menu-help"), [mi.MenuItem(tr("about"), role=mi.MenuRole.ABOUT)]
            )
        ]
    )


def page() -> mi.Node:
    # Its translations, and the language it chose, are the whole app's
    # while it's shown.
    mi.set_locales(
        {
            folder.name: (folder / "l10n.ftl").read_text(encoding="utf-8")
            for folder in sorted(LOCALES.iterdir())
            if (folder / "l10n.ftl").is_file()
        },
        fallback="en-US",
    )
    on_change: list[Retranslate] = [set_menu]
    set_menu()
    root = page_of(
        language_select(on_change),
        messages(on_change),
        formats(on_change),
        form(on_change),
    )
    root.gap = mi.Spacing.MD
    root.align_items = mi.Align.STRETCH

    def retranslate(_: str) -> None:
        for translate in on_change:
            translate()

    mi.language_changed.connect(retranslate)

    @root.destroyed.connect
    def put_back() -> None:
        mi.language_changed.disconnect(retranslate)
        mi.set_language(None)
        # No locales: the app's strings, and mitsuami's own, go back to
        # their defaults.
        mi.set_locales({})
        mi.set_menu_bar([])

    return root
