"""Switch: mitsuami's examples/switch.rs.

- Off and on, enabled and disabled. Switches draw no caption on most
  platforms, so each sits beside a `Text`; the label is its accessible
  name.
- A playground: the switch, and its properties to change.
- A raw platform setting (a native tweak). Switches have no semantic
  options past on and off: what platforms offer is each one's own.
"""

from __future__ import annotations

import ctypes
import itertools
from functools import cache

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
    heading,
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of


def setting(text: str | mi.Text, switch: mi.Switch) -> mi.Row:
    """A caption and a switch, as settings screens pair them."""
    label = mi.Text(text, grow=1.0) if isinstance(text, str) else text
    return mi.Row(label, switch, gap=mi.Spacing.MD, align_items=mi.Align.CENTER)


def gallery() -> mi.Node:
    return mi.Column(
        heading("States"),
        setting("Off", mi.Switch("Off")),
        setting("On", mi.Switch("On", checked=True)),
        setting("Off, disabled", mi.Switch("Off, disabled", enabled=False)),
        setting("On, disabled", mi.Switch("On, disabled", checked=True, enabled=False)),
        gap=mi.Spacing.SM,
    )


def playground() -> mi.Node:
    """One switch, and its properties to change."""
    switch = mi.Switch("Wi-Fi", checked=True)
    name = mi.Text("Wi-Fi", grow=1.0)
    flipped = caption("Not flipped yet")
    flips = 0

    label = mi.TextInput("Wi-Fi", a11y_label="Label")
    on = mi.Checkbox("On", checked=True)
    enabled = mi.Checkbox("Enabled", checked=True)

    @label.text_changed.connect
    def relabel(text: str) -> None:
        switch.text = text
        name.text = text

    on.toggled.connect(lambda value: setattr(switch, "checked", value))
    enabled.toggled.connect(lambda value: setattr(switch, "enabled", value))

    @switch.toggled.connect
    def flip(value: bool) -> None:
        nonlocal flips
        flips += 1
        on.checked = value
        flipped.text = "Flipped once" if flips == 1 else f"Flipped {flips} times"

    return section(
        "Try it",
        mi.Grid(
            mi.Text("Label"),
            label,
            mi.Text("On"),
            on,
            mi.Text("Enabled"),
            enabled,
            columns=[mi.Track.max_content(), mi.Track.fr()],
            column_gap=mi.Spacing.MD,
            row_gap=mi.Spacing.SM,
            align_items=mi.Align.CENTER,
        ),
        setting(name, switch),
        flipped,
    )


@cache
def _glib(name: str) -> ctypes.CDLL:
    """GLib or GObject, which GTK has loaded already."""
    return ctypes.CDLL(name)


# A flip still to land: its switch (with a reference held) and its state, by
# the key its timeout carries.
_landing: dict[int, tuple[int, bool]] = {}
_keys = itertools.count(1)


@ctypes.CFUNCTYPE(None, ctypes.c_void_p)
def _land(key: int) -> None:
    """A second on: the switch takes the state it was flipped to."""
    switch, on = _landing.pop(key)
    gtk("gtk_switch_set_state", ctypes.c_int)(switch, on)
    unref = _glib("libgobject-2.0.so.0").g_object_unref
    unref.argtypes = [ctypes.c_void_p]
    unref(switch)


@ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p)
def _delay_state(switch: int, on: int, _data: int | None) -> int:
    """`state-set`: lands the state a second later, and stops GTK's own."""
    gobject = _glib("libgobject-2.0.so.0")
    gobject.g_object_ref.argtypes = [ctypes.c_void_p]
    gobject.g_object_ref.restype = ctypes.c_void_p
    gobject.g_object_ref(switch)
    key = next(_keys)
    _landing[key] = (switch, bool(on))
    timeout = _glib("libglib-2.0.so.0").g_timeout_add_once
    timeout.argtypes = [ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    timeout.restype = ctypes.c_uint
    timeout(1000, ctypes.cast(_land, ctypes.c_void_p), key)
    return True  # GDK_EVENT_STOP: the state waits.


def delay_state(switch: int) -> None:
    """Connects `_delay_state`, once: a tweak runs again whenever the props
    change, and the widget's name marks it done. The handlers are the
    module's, so they outlive every switch."""
    if gtk("gtk_widget_get_name", restype=ctypes.c_char_p)(switch) == b"delayed":
        return
    gtk("gtk_widget_set_name", ctypes.c_char_p)(switch, b"delayed")
    connect = _glib("libgobject-2.0.so.0").g_signal_connect_data
    connect.argtypes = [
        ctypes.c_void_p,
        ctypes.c_char_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    connect.restype = ctypes.c_ulong
    connect(
        switch, b"state-set", ctypes.cast(_delay_state, ctypes.c_void_p), None, None, 0
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native switch."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSControlSizeSmall.
                lambda view: objc(view).setControlSize_(1),
                "AppKit: controlSize small, as macOS uses in dense settings lists.",
            ),
        ),
        gtk=Tweak(
            delay_state,
            "GTK: state-set delays the switch's state by a second after it's "
            "flipped, as GNOME shows a setting that takes time to apply.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(text="Tweaked"),
                "Qt Quick: a Switch draws its own text beside the track.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: OnContent and OffContent say On or Off beside the track."
        ),
    )
    return mi.Column(
        heading("A platform option"),
        setting("Plain", mi.Switch("Plain", checked=True)),
        setting("Tweaked", tweaked(mi.Switch("Tweaked", checked=True), tweak)),
        caption(tweak.about),
        gap=mi.Spacing.SM,
    )


def page() -> mi.Node:
    return page_of(gallery(), playground(), platform_option())
