"""mitsuami.raw against the registry and the header it was compiled with.

cffi checks a struct's layout, and a constant's value, against what the C
compiler saw in the header when the binding first uses it: this uses them
all, so a registry and a header that disagree fail here.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

import mitsuami as mi
from mitsuami import raw
from mitsuami import testing as t
from mitsuami.raw import ffi, lib
from mitsuami_gen.registry import Registry

ROOT = Path(__file__).parent.parent

embeds = pytest.mark.skipif(
    mi.toolkit() == mi.Toolkit.WINUI, reason="WinUI's loop can't be a host's"
)


@pytest.fixture
def only_the_toolkit_asked_for(monkeypatch: pytest.MonkeyPatch) -> None:
    """On Kirigami, GTK has no display to start on: an embedded instance once
    ran on GTK whatever was chosen, and the tests passed on the wrong one."""
    if mi.toolkit() == mi.Toolkit.QT:
        monkeypatch.setenv("GDK_BACKEND", "broadway")
        monkeypatch.setenv("BROADWAY_DISPLAY", ":99")


@pytest.fixture(scope="module")
def registry() -> Registry:
    folder = ROOT / "registry"
    return Registry.load(folder / "mimi.xml", sorted(folder.glob("mimi_*.xml")))


def test_struct_layouts_match_the_header(registry: Registry) -> None:
    for name in registry.structs:
        assert ffi.sizeof(name) > 0, name


def test_constants_match_the_header(registry: Registry) -> None:
    for group in registry.enums.values():
        for value in group.values:
            assert getattr(lib, value.name) == value.value, value.name
            assert getattr(raw, value.name) == value.value, value.name
    for value in registry.constants:
        if isinstance(value.value, int):
            assert getattr(lib, value.name) == value.value, value.name
        assert getattr(raw, value.name) == value.value, value.name


def test_every_command_is_bound(registry: Registry) -> None:
    for name in registry.commands:
        assert callable(getattr(raw, name)), name


def test_library_is_this_major() -> None:
    version = raw.mimiGetApiVersion()
    assert raw.MIMI_VERSION_MAJOR(version) == raw.API_VERSION[0]
    assert raw.MIMI_VERSION_MAJOR(raw.MIMI_CURRENT_API_VERSION) == raw.API_VERSION[0]


def test_extension_not_enabled_is_unsupported() -> None:
    # No instance has enabled MIMI_ROP_extras: its functions aren't loaded.
    node = ffi.new("MimiNode *")
    result = raw.mimiCreateTextAreaROP(raw.MIMI_NULL_HANDLE, ffi.NULL, node, node)
    assert result == raw.MIMI_ERROR_FUNCTION_UNSUPPORTED


def test_helpers_fill_their_structs() -> None:
    length = raw.mimiLengthSpacing(raw.MIMI_SPACING_LG)
    assert length.unit == raw.MIMI_LENGTH_UNIT_SPACING
    assert length.value == raw.MIMI_SPACING_LG
    edges = raw.mimiEdgesAll(length)
    for side in ("top", "end", "bottom", "start"):
        assert getattr(edges, side).unit == raw.MIMI_LENGTH_UNIT_SPACING
    color = raw.mimiColorRgba(1, 2, 3, 4)
    assert (color.semantic, color.r, color.a) == (raw.MIMI_SEMANTIC_COLOR_NONE, 1, 4)


def test_a_node_listener_hears_first_and_last(
    mitsuami_app: Callable[..., None],
) -> None:
    # As a plug-in follows its nodes: its listener hears each event before
    # the app's callback, NODE_DESTROYED last, and its data is found by its
    # function alone.
    heard: list[str] = []
    found: list[object] = []

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        heard.append(f"listener {ffi.from_handle(user_data)} {event.type}")

    data = ffi.new_handle("button")

    def steps() -> Iterator[None]:
        button = mi.Button("Press")
        button.clicked.connect(lambda: heard.append("app clicked"))
        assert raw.MIMI_SUCCEEDED(
            raw.mimiAddNodeListener(button.handle, listener, data)
        )
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
        flag = ffi.new("MimiBool32 *")
        got = ffi.new("void **")
        raw.mimiGetNodeListenerData(button.handle, listener, flag, got)
        found.append((bool(flag[0]), ffi.from_handle(got[0])))
        yield
        t.activate(t.one(t.by_text(window, "Press")))
        yield
        button.destroy()
        yield
        yield

    mitsuami_app(steps)
    clicked = f"listener button {raw.MIMI_TYPE_EVENT_DATA_CLICKED}"
    destroyed = f"listener button {raw.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED}"
    assert found == [(True, "button")]
    assert heard.index(clicked) < heard.index("app clicked")
    assert heard[-1] == destroyed


def test_a_nodes_user_data_swapped_comes_with_its_next_event(
    mitsuami_app: Callable[..., None],
) -> None:
    # The event carries what mimiSetNodeUserData gave last; NULL keeps the
    # node watched, so NODE_DESTROYED still comes.
    carried: list[tuple[int, object]] = []
    first, second = ffi.new_handle("first"), ffi.new_handle("second")

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        header: Any = ffi.new("MimiEventDataNodeHeader *")
        if lib.mimiGetEventNode(event, header) == 0:
            data = header.nodeUserData
            name = None if data == ffi.NULL else ffi.from_handle(data)
            carried.append((int(event.type), name))

    def steps() -> Iterator[None]:
        button = mi.Button("Press")
        assert raw.MIMI_SUCCEEDED(
            raw.mimiAddNodeListener(button.handle, listener, ffi.NULL)
        )
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
        yield
        raw.mimiSetNodeUserData(button.handle, first)
        t.activate(t.one(t.by_text(window, "Press")))
        yield
        raw.mimiSetNodeUserData(button.handle, second)
        t.activate(t.one(t.by_text(window, "Press")))
        yield
        raw.mimiSetNodeUserData(button.handle, ffi.NULL)
        button.destroy()
        yield
        yield

    mitsuami_app(steps)
    clicked = raw.MIMI_TYPE_EVENT_DATA_CLICKED
    assert [c for c in carried if c[0] == clicked] == [
        (clicked, "first"),
        (clicked, "second"),
    ]
    assert carried[-1] == (raw.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED, None)


def test_the_app_ending_with_listeners_timers_and_requests_live(
    mitsuami_app: Callable[..., None],
) -> None:
    # The run ends with a timer, a request and a node listener still live:
    # the request is answered once, the listener hears NODE_DESTROYED last,
    # the timer stops, and the binding holds no handle afterwards.
    heard: list[int] = []
    answers: list[object] = []
    ticks: list[int] = []

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        heard.append(int(event.type))

    def steps() -> Iterator[None]:
        button = mi.Button("Live")
        raw.mimiAddNodeListener(button.handle, listener, ffi.NULL)
        mi.Window("Test", mi.Column(button), size=(200, 100))
        mi.every(0.01, lambda: ticks.append(1))
        alert = mi.show_alert("Open", "Still open as the app ends.")
        alert.add_done_callback(lambda request: answers.append(request))
        yield
        mi.exit()
        yield

    mitsuami_app(steps)
    seen = len(ticks)
    assert len(answers) == 1
    assert heard[-1] == raw.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED
    assert not mi._core.APP.handles
    assert len(ticks) == seen


ADHOC_NAME = b"MIMI_XPYT_events"
ADHOC_NUMBER = raw.MIMI_ADHOC_EXTENSION_NUMBER_LAST


# What the ad hoc extension hears of its instances, and its nodes: kept for
# the process, as its registration is.
ADHOC_LOG: list[tuple[str, int]] = []


@ffi.callback("PFN_mimiInstanceEnding")
def _adhoc_instance_ending(instance: Any) -> None:
    ADHOC_LOG.append(("instance ending", 0))


def _register_adhoc() -> None:
    """An app's own extension, registered from Python: no functions, only
    its range of values, for its own events. Once per process."""
    if ADHOC_NAME.decode() in mi.extensions():
        return
    name = ffi.new("char[]", ADHOC_NAME)
    info = ffi.new(
        "MimiExtensionRegistrationInfo *",
        {
            "type": raw.MIMI_TYPE_EXTENSION_REGISTRATION_INFO,
            "apiVersion": raw.MIMI_CURRENT_API_VERSION,
            "extensionName": name,
            "extensionVersion": 1,
            "extensionNumber": ADHOC_NUMBER,
            "pfnInstanceEnding": _adhoc_instance_ending,
        },
    )
    assert raw.MIMI_SUCCEEDED(raw.mimiRegisterExtension(info))


def test_an_extensions_own_event_reaches_its_nodes_listener(
    mitsuami_app: Callable[..., None],
) -> None:
    # Emitted about a node: its listener hears it before mimiEmitEvent
    # returns, and the app's callback gets it too.
    _register_adhoc()
    # Its first node event: 101 in its range.
    own = 1000000000 + (ADHOC_NUMBER - 1) * 1000 + 101
    heard = ADHOC_LOG
    heard.clear()
    seen_by_app: list[int] = []

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        heard.append(("listener", int(event.type)))

    def steps() -> Iterator[None]:
        button = mi.Button("Emits")
        raw.mimiAddNodeListener(button.handle, listener, ffi.NULL)
        button._dispatch_more = lambda event: seen_by_app.append(int(event.type))
        mi.Window("Test", mi.Column(button), size=(200, 100))
        yield
        event: Any = ffi.new(
            "MimiEventDataNodeHeader *", {"type": own, "node": button.handle}
        )
        base = ffi.cast("const MimiEventDataBaseHeader *", event)
        heard.append(("emitted", raw.mimiEmitEvent(mi._core.APP.instance, base)))
        yield

    mitsuami_app(steps, extensions=[ADHOC_NAME.decode()])
    at = heard.index(("listener", own))
    assert heard[at + 1] == ("emitted", raw.MIMI_SUCCESS)
    assert seen_by_app == [own]
    # As the instance that enabled it ends: once.
    assert heard.count(("instance ending", 0)) == 1


def test_an_extension_hears_its_instance_end_before_its_nodes(
    mitsuami_app: Callable[..., None],
) -> None:
    # A run that ends with its window open: the extension hears its
    # instance end before the nodes' listeners hear them go (c-api 566ba1e).
    _register_adhoc()
    heard = ADHOC_LOG
    heard.clear()

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        heard.append(("listener", int(event.type)))

    def steps() -> Iterator[None]:
        button = mi.Button("Ends")
        raw.mimiAddNodeListener(button.handle, listener, ffi.NULL)
        mi.Window("Test", mi.Column(button), size=(200, 100))
        yield

    mitsuami_app(steps, extensions=[ADHOC_NAME.decode()])
    destroyed = ("listener", raw.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED)
    assert heard.index(("instance ending", 0)) < heard.index(destroyed)


@embeds
@pytest.mark.usefixtures("only_the_toolkit_asked_for")
def test_destroying_an_embedded_instance_cancels_what_waits() -> None:
    # A host that destroys its instance mid-request, its run never ended:
    # the request's listener hears its one answer, cancelled, during
    # mimiDestroyInstance, before the window's nodes go. The window is
    # made at INSTANCE_READY: an embedded instance with none then ends.
    order: list[str] = []
    made: dict[str, Any] = {}

    @ffi.callback("PFN_mimiEventCallback")
    def on_event(event: Any, user_data: Any) -> None:
        if event.type == raw.MIMI_TYPE_EVENT_DATA_NODE_DESTROYED:
            order.append("node destroyed")
        elif event.type == raw.MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
            size = {"width": 200, "height": 100}
            window_info = ffi.new(
                "MimiWindowCreateInfo *",
                {"type": raw.MIMI_TYPE_WINDOW_CREATE_INFO, "size": size},
            )
            window = ffi.new("MimiNode *")
            result = raw.mimiCreateWindow(made["instance"], window_info, window)
            order.append(f"window {result}")
            made["window"] = window[0]

    @ffi.callback("PFN_mimiNodeListener")
    def answered(event: Any, user_data: Any) -> None:
        header: Any = ffi.new("MimiEventDataRequestHeader *")
        if lib.mimiGetEventRequest(event, header) == 0:
            order.append(f"answered {int(header.outcome)}")

    app_id = ffi.new("char[]", b"com.example.Embedded")
    app_name = ffi.new("char[]", b"Embedded")
    info = ffi.new(
        "MimiInstanceCreateInfo *",
        {
            "type": raw.MIMI_TYPE_INSTANCE_CREATE_INFO,
            "flags": raw.MIMI_INSTANCE_CREATE_EMBEDDED_BIT,
            "applicationInfo": {
                "id": app_id,
                "name": app_name,
                "apiVersion": raw.MIMI_CURRENT_API_VERSION,
            },
            "pfnEventCallback": on_event,
        },
    )
    instance = ffi.new("MimiInstance *")
    assert raw.MIMI_SUCCEEDED(raw.mimiCreateInstance(info, instance))
    made["instance"] = instance[0]
    for _ in range(200):
        if "window" in made:
            break
        raw.mimiPumpEvents(instance[0], 10_000_000)
    assert order == [f"window {raw.MIMI_SUCCESS}"]
    title = ffi.new("char[]", b"Waiting")
    alert = ffi.new(
        "MimiAlertInfo *",
        {"type": raw.MIMI_TYPE_ALERT_INFO, "window": made["window"], "title": title},
    )
    request = ffi.new("MimiRequest *")
    assert raw.MIMI_SUCCEEDED(raw.mimiShowAlert(instance[0], alert, request))
    assert raw.MIMI_SUCCEEDED(
        raw.mimiSetRequestListener(request[0], answered, ffi.NULL)
    )
    for _ in range(5):
        raw.mimiPumpEvents(instance[0], 10_000_000)
    raw.mimiDestroyInstance(instance[0])
    cancelled = f"answered {raw.MIMI_REQUEST_OUTCOME_CANCELLED}"
    assert [o for o in order if o.startswith("answered")] == [cancelled]
    assert order.index(cancelled) < order.index("node destroyed")


@embeds
@pytest.mark.usefixtures("only_the_toolkit_asked_for")
def test_an_embedded_instance_without_windows_runs_until_ended() -> None:
    # RUNS_WITHOUT_WINDOWS beside EMBEDDED: no window at INSTANCE_READY,
    # and it lives through the host's pumps until mimiRequestExit ends it.
    events: list[str] = []

    @ffi.callback("PFN_mimiEventCallback")
    def on_event(event: Any, user_data: Any) -> None:
        if event.type == raw.MIMI_TYPE_EVENT_DATA_INSTANCE_READY:
            events.append("ready")
        elif event.type == raw.MIMI_TYPE_EVENT_DATA_INSTANCE_ENDED:
            events.append("ended")

    app_id = ffi.new("char[]", b"com.example.Windowless")
    app_name = ffi.new("char[]", b"Windowless")
    info = ffi.new(
        "MimiInstanceCreateInfo *",
        {
            "type": raw.MIMI_TYPE_INSTANCE_CREATE_INFO,
            "flags": raw.MIMI_INSTANCE_CREATE_EMBEDDED_BIT
            | raw.MIMI_INSTANCE_CREATE_RUNS_WITHOUT_WINDOWS_BIT,
            "applicationInfo": {
                "id": app_id,
                "name": app_name,
                "apiVersion": raw.MIMI_CURRENT_API_VERSION,
            },
            "pfnEventCallback": on_event,
        },
    )
    instance = ffi.new("MimiInstance *")
    assert raw.MIMI_SUCCEEDED(raw.mimiCreateInstance(info, instance))
    for _ in range(20):
        raw.mimiPumpEvents(instance[0], 10_000_000)
    alive = list(events)
    # Still alive: a window can be made after the host's own setup.
    window_info = ffi.new(
        "MimiWindowCreateInfo *", {"type": raw.MIMI_TYPE_WINDOW_CREATE_INFO}
    )
    window = ffi.new("MimiNode *")
    made = raw.mimiCreateWindow(instance[0], window_info, window)
    assert raw.MIMI_SUCCEEDED(raw.mimiRequestExit(instance[0]))
    for _ in range(50):
        if "ended" in events:
            break
        raw.mimiPumpEvents(instance[0], 10_000_000)
    raw.mimiDestroyInstance(instance[0])
    assert alive == ["ready"]
    assert made == raw.MIMI_SUCCESS
    assert events == ["ready", "ended"]


def test_a_menu_listener_takes_the_menu_bars_choices(
    mitsuami_app: Callable[..., None],
) -> None:
    # As a plug-in that sets the app's menus would: with a listener on the
    # menu bar, its choices go there and not to the app; NULL gives them
    # back.
    heard: list[int] = []
    chosen: list[str] = []
    save = mi.Shortcut("s", mi.ShortcutModifierFlags.PRIMARY)

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        heard.append(int(event.type))

    def steps() -> Iterator[None]:
        button = mi.Button("Focus me")
        window = mi.Window("Test", mi.Column(button), size=(200, 100))
        mi.set_menu_bar(
            [
                mi.Submenu(
                    "File", [mi.MenuItem("Save", lambda: chosen.append("save"), save)]
                )
            ]
        )
        instance = mi._core.APP.instance
        bar = raw.MIMI_MENU_TARGET_MENU_BAR
        assert raw.MIMI_SUCCEEDED(
            raw.mimiSetMenuListener(instance, bar, listener, ffi.NULL)
        )
        yield
        node = t.one(t.by_text(window, "Focus me"))
        t.focus_as_user(node)
        yield
        t.press_key(node, save)
        yield
        assert raw.MIMI_SUCCEEDED(
            raw.mimiSetMenuListener(instance, bar, ffi.NULL, ffi.NULL)
        )
        t.press_key(node, save)
        yield

    mitsuami_app(steps)
    assert heard == [raw.MIMI_TYPE_EVENT_DATA_MENU_ITEM_CHOSEN]
    assert chosen == ["save"]


def test_an_instance_listener_hears_events_about_no_node_first(
    mitsuami_app: Callable[..., None],
) -> None:
    # As a plug-in's views hear what the app hears: the language changing,
    # before the app's callback; removed, no more.
    heard: list[str] = []

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        if event.type == raw.MIMI_TYPE_EVENT_DATA_LANGUAGE_CHANGED:
            heard.append("listener")

    def app_heard(tag: str) -> None:
        heard.append(f"app {tag}")

    def steps() -> Iterator[None]:
        mi.language_changed.connect(app_heard)
        mi.Window("Test", size=(200, 100))
        instance = mi._core.APP.instance
        mi.set_locales({"en": "hello = Hello", "pt-BR": "hello = Olá"})
        yield
        heard.clear()
        raw.mimiAddInstanceListener(instance, listener, ffi.NULL)
        mi.set_language("pt-BR")
        yield
        raw.mimiRemoveInstanceListener(instance, listener, ffi.NULL)
        mi.set_language("en")
        yield

    try:
        mitsuami_app(steps)
    finally:
        mi.language_changed.disconnect(app_heard)
    assert heard == ["listener", "app pt-BR", "app en"]


def _translate_extension(instance: Any, name: bytes, id: bytes) -> str:
    count = ffi.new("uint32_t *")
    args = (instance, name, id, 0, ffi.NULL)
    assert raw.mimiTranslateExtension(*args, 0, count, ffi.NULL) == raw.MIMI_SUCCESS
    text = ffi.new("char[]", count[0])
    assert raw.mimiTranslateExtension(*args, count[0], count, text) == raw.MIMI_SUCCESS
    written = bytes(ffi.buffer(text, count[0]))
    return written.decode().rstrip("\0")


def _extension_locales(instance: Any, name: bytes, locales: dict[str, str]) -> int:
    keep = [
        ffi.new("char[]", text.encode()) for pair in locales.items() for text in pair
    ]
    array = ffi.new(
        "MimiLocale[]",
        [
            {"language": keep[2 * i], "source": keep[2 * i + 1]}
            for i in range(len(locales))
        ],
    )
    return raw.mimiSetExtensionLocales(instance, name, len(locales), array, ffi.NULL)


def test_an_extensions_own_translations_follow_the_apps_language(
    mitsuami_app: Callable[..., None],
) -> None:
    # A plug-in's catalogs, apart from the app's: the same id is each its
    # own, and they follow the app's language. Replacing them is a language
    # change, which the extension hears; one it didn't enable is refused.
    _register_adhoc()
    texts: list[str] = []
    results: list[int] = []
    heard: list[str] = []

    @ffi.callback("PFN_mimiNodeListener")
    def listener(event: Any, user_data: Any) -> None:
        if event.type == raw.MIMI_TYPE_EVENT_DATA_LANGUAGE_CHANGED:
            heard.append("listener")

    def app_heard(tag: str) -> None:
        heard.append(f"app {tag}")

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        instance = mi._core.APP.instance
        mi.set_locales({"en": "hello = App", "pt-BR": "hello = Aplicativo"})
        mi.set_language("en")
        yield
        raw.mimiAddInstanceListener(instance, listener, ffi.NULL)
        mi.language_changed.connect(app_heard)
        own = {"en": "hello = Plug-in", "pt-BR": "hello = Extensão"}
        results.append(_extension_locales(instance, ADHOC_NAME, own))
        yield
        texts.append(_translate_extension(instance, ADHOC_NAME, b"hello"))
        texts.append(mi.translate("hello"))
        mi.set_language("pt-BR")
        yield
        texts.append(_translate_extension(instance, ADHOC_NAME, b"hello"))
        results.append(_extension_locales(instance, b"MIMI_XPYT_absent", own))
        raw.mimiRemoveInstanceListener(instance, listener, ffi.NULL)

    try:
        mitsuami_app(steps, extensions=[ADHOC_NAME.decode()])
    finally:
        mi.language_changed.disconnect(app_heard)
    assert texts == ["Plug-in", "App", "Extensão"]
    assert results == [raw.MIMI_SUCCESS, raw.MIMI_ERROR_EXTENSION_NOT_PRESENT]
    # Once for its catalogs, once for the app's language: the app hears
    # both, unable to tell them apart.
    assert heard == ["listener", "app en", "listener", "app pt-BR"]


def test_the_instances_thread_is_told_on_any_thread(
    mitsuami_app: Callable[..., None],
) -> None:
    # What an extension checks before what it keeps per thread: true on
    # the app's thread, false on another, which may ask too.
    seen: list[object] = []

    def ask() -> object:
        answer = ffi.new("MimiBool32 *")
        result = lib.mimiIsInstanceThread(mi._core.APP.instance, answer)
        return result, bool(answer[0])

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Text("Threads"), size=(200, 100))
        seen.append(ask())
        other: list[object] = []
        thread = threading.Thread(target=lambda: other.append(ask()))
        thread.start()
        thread.join()
        seen.extend(other)
        yield

    mitsuami_app(steps)
    assert seen == [(lib.MIMI_SUCCESS, True), (lib.MIMI_SUCCESS, False)]
