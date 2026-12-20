"""What belongs to the app as a whole: its language and translations, the
tray, notifications, the platform's metrics, and the app's own events."""

from __future__ import annotations

import datetime
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mitsuami.raw import ffi, lib

from ._core import NodeCore, path_bytes, read_utf8, utf8, verify_access
from ._enums import (
    CurrencyDisplay,
    DateTimeStyle,
    MenuTarget,
    NumberFormatFlags,
    NumberStyle,
    Toolkit,
    TranslationArgType,
)
from ._errors import check
from ._menus import MenuEntry, TrayIcon, set_tray_menu, unfollow
from ._signal import Signal
from ._values import Size

type CData = Any

reopened: Signal[[tuple[str, ...], tuple[Path, ...], Path | None]] = Signal()
"""The app was launched again while it runs as a single instance
(`InstanceCreateFlags.SINGLE_INSTANCE`), or asked to open files: the new
launch's arguments, the files, and the folder it was started in (which
relative ones are from; None where the platform doesn't say)."""

language_changed: Signal[[str]] = Signal()
"""The app's language changed (the user's, or `set_language`), or an
extension's translations were replaced: retranslate what's shown. The
app's BCP 47 tag."""

notification_activated: Signal[[str]] = Signal()
"""The user clicked a notification the app showed: the id it was shown
with."""


def extensions() -> dict[str, int]:
    """The extensions this library has, by name, with their versions: its
    own, and the plug-ins it found (in `MIMI_EXTENSION_PATH`'s folders and
    `mitsuami/extensions` beside it) or `load_extension` loaded. Enable one
    by name in `run`. Any thread may ask, before `run` too."""
    count = ffi.new("uint32_t *")
    check(
        lib.mimiEnumerateInstanceExtensionProperties(0, count, ffi.NULL),
        "mimiEnumerateInstanceExtensionProperties",
    )
    found = ffi.new("MimiExtensionProperties[]", count[0])
    for i in range(count[0]):
        found[i].type = lib.MIMI_TYPE_EXTENSION_PROPERTIES
    check(
        lib.mimiEnumerateInstanceExtensionProperties(count[0], count, found),
        "mimiEnumerateInstanceExtensionProperties",
    )
    return {
        read_utf8(found[i].extensionName): int(found[i].extensionVersion)
        for i in range(count[0])
    }


def load_extension(path: str | os.PathLike[str]) -> None:
    """Loads the plug-in at `path`, which registers its extensions, for an
    app that ships one where the library doesn't look: before `run`, which
    enables it by name. Its code runs, so it's the app's to vouch for.
    `path` is absolute: the library refuses a relative one, which would
    depend on the working folder. Loading one again does nothing."""
    check(lib.mimiLoadExtensionLibrary(path_bytes(path)), "mimiLoadExtensionLibrary")


def instance_time() -> float:
    """How far the app's clock has run, in seconds: the one its timers fire
    by, which in a test is the test's."""
    micro: CData = ffi.new("uint64_t *")
    check(lib.mimiGetInstanceTime(verify_access(), micro), "mimiGetInstanceTime")
    return int(micro[0]) / 1_000_000


def toolkit() -> Toolkit:
    """The toolkit the app runs on: AppKit, WinUI, Win32, GTK or Qt
    (Kirigami), the library's own, or, for one built with two, the one
    chosen as the app starts. Any thread may ask; before `run`, it's the
    one that would be chosen with every toolkit allowed."""
    return Toolkit(lib.mimiGetToolkit())


# ── Language and translations ───────────────────────────────────────────────


def set_locales(locales: Mapping[str, str], fallback: str | None = None) -> None:
    """The app's translations: Fluent sources (as in a `.ftl` file) by BCP 47
    tag (`pt-BR`). The app shows the first of the user's languages it has,
    else `fallback` (None: the first given). mitsuami's own strings follow.
    A source that doesn't parse, or a `fallback` that isn't a tag, is
    refused (`Result.ERROR_VALIDATION_FAILURE`)."""
    instance = verify_access()
    keep = [ffi.new("char[]", utf8(text)) for pair in locales.items() for text in pair]
    array = ffi.new(
        "MimiLocale[]",
        [
            {
                "language": keep[2 * i],
                "source": keep[2 * i + 1],
            }
            for i in range(len(locales))
        ],
    )
    fallback_c = ffi.NULL if fallback is None else utf8(fallback)
    check(
        lib.mimiSetLocales(instance, len(locales), array, fallback_c), "mimiSetLocales"
    )


def set_language(language: str | None) -> None:
    """Shows the app in `language`, if it has translations for it, over the
    user's languages; None goes back to them."""
    instance = verify_access()
    value = ffi.NULL if language is None else utf8(language)
    check(lib.mimiSetLanguage(instance, value), "mimiSetLanguage")


def language() -> str:
    """The app's language, a BCP 47 tag."""
    instance = verify_access()
    count: CData = ffi.new("uint32_t *")
    check(lib.mimiGetLanguage(instance, 0, count, ffi.NULL), "mimiGetLanguage")
    text = ffi.new("char[]", count[0])
    check(lib.mimiGetLanguage(instance, count[0], count, text), "mimiGetLanguage")
    return read_utf8(text)


type TranslationArg = str | int | float | datetime.datetime | None


def translation_args(args: Mapping[str, TranslationArg]) -> tuple[CData, list[object]]:
    """`args` as `MimiTranslationArg`s, and what keeps their strings."""
    keep: list[object] = []
    items: list[dict[str, object]] = []
    for name, value in args.items():
        name_c = ffi.new("char[]", utf8(name))
        keep.append(name_c)
        item: dict[str, object] = {"name": name_c}
        if value is None:
            item["argType"] = int(TranslationArgType.NONE)
        elif isinstance(value, str):
            string = ffi.new("char[]", utf8(value))
            keep.append(string)
            item |= {"argType": int(TranslationArgType.STRING), "string": string}
        elif isinstance(value, datetime.datetime):
            item |= {
                "argType": int(TranslationArgType.DATE),
                "number": value.timestamp(),
            }
        else:
            item |= {"argType": int(TranslationArgType.NUMBER), "number": float(value)}
        items.append(item)
    array = ffi.new("MimiTranslationArg[]", items) if items else ffi.NULL
    return array, keep


def translate(id: str, **args: TranslationArg) -> str:
    """The message `id` in the app's language, with its arguments: strings,
    numbers formatted for the language, moments (Fluent's `DATETIME`), and
    None for no value (a selector's default variant, an empty placeable).
    A message no locale has comes back as its id."""
    instance = verify_access()
    array, _keep = translation_args(args)
    id_c = utf8(id)
    count: CData = ffi.new("uint32_t *")
    check(
        lib.mimiTranslate(instance, id_c, len(args), array, 0, count, ffi.NULL),
        "mimiTranslate",
    )
    text = ffi.new("char[]", count[0])
    check(
        lib.mimiTranslate(instance, id_c, len(args), array, count[0], count, text),
        "mimiTranslate",
    )
    return read_utf8(text)


def format_number(
    value: float,
    *,
    style: NumberStyle | None = None,
    currency: str | None = None,
    currency_display: CurrencyDisplay = CurrencyDisplay.SYMBOL,
    use_grouping: bool | None = None,
    minimum_integer_digits: int | None = None,
    minimum_fraction_digits: int | None = None,
    maximum_fraction_digits: int | None = None,
    minimum_significant_digits: int | None = None,
    maximum_significant_digits: int | None = None,
) -> str:
    """`value` as the user's region writes numbers, by the platform's
    formatter, as `translate` writes them: for a number outside any message.
    The options are Fluent's `NUMBER()`'s; one left out is the style's own.
    A `currency` (an ISO 4217 code, `EUR`) makes the style a currency's."""
    instance = verify_access()
    if style is None and currency is not None:
        style = NumberStyle.CURRENCY
    fields = {
        "style": (style, NumberFormatFlags.STYLE),
        "useGrouping": (use_grouping, NumberFormatFlags.USE_GROUPING),
        "minimumIntegerDigits": (
            minimum_integer_digits,
            NumberFormatFlags.MINIMUM_INTEGER_DIGITS,
        ),
        "minimumFractionDigits": (
            minimum_fraction_digits,
            NumberFormatFlags.MINIMUM_FRACTION_DIGITS,
        ),
        "maximumFractionDigits": (
            maximum_fraction_digits,
            NumberFormatFlags.MAXIMUM_FRACTION_DIGITS,
        ),
        "minimumSignificantDigits": (
            minimum_significant_digits,
            NumberFormatFlags.MINIMUM_SIGNIFICANT_DIGITS,
        ),
        "maximumSignificantDigits": (
            maximum_significant_digits,
            NumberFormatFlags.MAXIMUM_SIGNIFICANT_DIGITS,
        ),
    }
    currency_c = ffi.NULL if currency is None else ffi.new("char[]", utf8(currency))
    info: dict[str, object] = {
        "type": lib.MIMI_TYPE_NUMBER_FORMAT,
        "currency": currency_c,
        "currencyDisplay": int(currency_display),
    }
    mask = NumberFormatFlags.NONE
    for field, (given, bit) in fields.items():
        if given is not None:
            info[field] = int(given)
            mask |= bit
    info["mask"] = int(mask)
    format_c = ffi.new("MimiNumberFormat *", info)
    count: CData = ffi.new("uint32_t *")
    check(
        lib.mimiFormatNumber(instance, value, format_c, 0, count, ffi.NULL),
        "mimiFormatNumber",
    )
    text = ffi.new("char[]", count[0])
    check(
        lib.mimiFormatNumber(instance, value, format_c, count[0], count, text),
        "mimiFormatNumber",
    )
    return read_utf8(text)


def format_datetime(
    when: datetime.datetime | float,
    *,
    date_style: DateTimeStyle = DateTimeStyle.NONE,
    time_style: DateTimeStyle = DateTimeStyle.NONE,
) -> str:
    """`when` (a datetime, or seconds since 1970, UTC) as the user's region
    writes dates and times, in the user's time zone, as `translate` writes
    them. Fluent's `DATETIME()` styles; neither given: the date, short. A
    naive datetime is local time, as `datetime.timestamp` reads it."""
    instance = verify_access()
    seconds = when.timestamp() if isinstance(when, datetime.datetime) else when
    format_c = ffi.new(
        "MimiDateTimeFormat *",
        {
            "type": lib.MIMI_TYPE_DATE_TIME_FORMAT,
            "dateStyle": int(date_style),
            "timeStyle": int(time_style),
        },
    )
    count: CData = ffi.new("uint32_t *")
    check(
        lib.mimiFormatDateTime(instance, seconds, format_c, 0, count, ffi.NULL),
        "mimiFormatDateTime",
    )
    text = ffi.new("char[]", count[0])
    check(
        lib.mimiFormatDateTime(instance, seconds, format_c, count[0], count, text),
        "mimiFormatDateTime",
    )
    return read_utf8(text)


# ── The tray ────────────────────────────────────────────────────────────────


def set_tray(
    *,
    title: str | None = None,
    icon_name: str | None = None,
    icon_file: str | os.PathLike[str] | None = None,
    icon_data: bytes | None = None,
    dark_icon_file: str | os.PathLike[str] | None = None,
    dark_icon_data: bytes | None = None,
    tooltip: str | None = None,
    menu: Sequence[MenuEntry] = (),
) -> None:
    """Shows the app's tray icon (a status item on macOS, an icon in the
    notification area elsewhere), or changes it. Its icon is a themed one
    by name, an image file, or an image's bytes (PNG everywhere) as the app
    embeds it; a dark one, where the platform wants one, the same. Choosing
    an item of its menu calls its action."""
    instance = verify_access()
    set_tray_menu(
        instance,
        TrayIcon(
            title, icon_name, icon_file, icon_data, dark_icon_file, dark_icon_data
        ),
        tooltip,
        menu,
    )


def remove_tray() -> None:
    """Takes the tray icon away."""
    check(lib.mimiRemoveTray(verify_access()), "mimiRemoveTray")
    unfollow((0, int(MenuTarget.TRAY)))


def tray_shown() -> bool:
    """Whether the tray icon shows: a desktop may have nowhere to show one."""
    shown: CData = ffi.new("MimiBool32 *")
    check(lib.mimiGetTrayShown(verify_access(), shown), "mimiGetTrayShown")
    return bool(shown[0])


# ── Notifications, the platform ─────────────────────────────────────────────


def withdraw_notification(id: str) -> None:
    """Takes away the notification shown with this id, if it's still there."""
    check(
        lib.mimiWithdrawNotification(verify_access(), utf8(id)),
        "mimiWithdrawNotification",
    )


@dataclass(frozen=True, slots=True)
class PlatformMetrics:
    """The platform's metrics now: its scale, each text style's font size,
    the user's settings, the spacing scale, where containers put their
    content, and a split's divider."""

    scale_factor: float
    body_size: float
    large_title_size: float
    title_size: float
    headline_size: float
    callout_size: float
    caption_size: float
    monospace_size: float
    dark_mode: bool
    high_contrast: bool
    reduced_motion: bool
    spacing_xs: float
    """The spacing scale, in points: what `Spacing.XS` to `Spacing.XL`, and
    `Spacing.INDENT`, are on this platform."""
    spacing_sm: float
    spacing_md: float
    spacing_lg: float
    spacing_xl: float
    spacing_indent: float
    tab_insets: Insets
    """Where a tab view puts its content, from its edges, in points."""
    group_insets: Insets
    """Where a group without a title puts its content."""
    titled_group_insets: Insets
    """Where a group with a title puts its content."""
    text_area_insets: Insets
    """Where a text area puts its first line."""
    split_divider: float
    """A split's divider's thickness, in points."""


def _insets(i: CData) -> Insets:
    return Insets(float(i.top), float(i.end), float(i.bottom), float(i.start))


def platform_metrics() -> PlatformMetrics:
    metrics: CData = ffi.new(
        "MimiPlatformMetrics *", {"type": lib.MIMI_TYPE_PLATFORM_METRICS}
    )
    check(
        lib.mimiGetPlatformMetrics(verify_access(), metrics), "mimiGetPlatformMetrics"
    )
    m = metrics[0]
    return PlatformMetrics(
        float(m.scaleFactor),
        float(m.bodySize),
        float(m.largeTitleSize),
        float(m.titleSize),
        float(m.headlineSize),
        float(m.calloutSize),
        float(m.captionSize),
        float(m.monospaceSize),
        bool(m.darkMode),
        bool(m.highContrast),
        bool(m.reducedMotion),
        float(m.spacingXs),
        float(m.spacingSm),
        float(m.spacingMd),
        float(m.spacingLg),
        float(m.spacingXl),
        float(m.spacingIndent),
        _insets(m.tabInsets),
        _insets(m.groupInsets),
        _insets(m.titledGroupInsets),
        _insets(m.textAreaInsets),
        float(m.splitDivider),
    )


def work_area(window: NodeCore | None = None) -> Size:
    """The size of the work area (the screen less the platform's bars and
    docks) of the screen `window` is on, or the main one."""
    size: CData = ffi.new("MimiExtent2Df *")
    handle = ffi.NULL if window is None else window.handle
    check(lib.mimiGetWorkArea(verify_access(), handle, size), "mimiGetWorkArea")
    return Size._from_c(size[0])


@dataclass(frozen=True, slots=True)
class Insets:
    """Distances from a box's edges, in points; start and end follow the
    text's direction."""

    top: float
    end: float
    bottom: float
    start: float


def text_area_insets() -> Insets:
    """Where a text area's first line starts on this platform, from its
    edges: what a hint laid over it lines up with."""
    insets: CData = ffi.new("MimiInsets *")
    check(lib.mimiGetTextAreaInsets(verify_access(), insets), "mimiGetTextAreaInsets")
    return _insets(insets[0])


def count_graphemes(text: str) -> int:
    """How many characters as people see them `text` holds (a flag, an emoji
    of several, a letter and its accent are one each): what `select_text`
    counts."""
    data = text.encode()
    count: CData = ffi.new("uint32_t *")
    check(lib.mimiCountGraphemes(data, len(data), count), "mimiCountGraphemes")
    return int(count[0])


def show_fatal_error(title: str, message: str) -> None:
    """Tells the user the app can't go on, the platform's own way: for an
    error before or outside the app's run. Call it on the main thread."""
    check(lib.mimiShowFatalError(utf8(title), utf8(message)), "mimiShowFatalError")
