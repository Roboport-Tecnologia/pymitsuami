"""The platform underneath: each toolkit's native extension, and tweaks that
run on a node's own native object.

Each platform's extension is its toolkit's, as `mimiGetToolkit` says:
the table below is that pairing, which the registry says only in prose.
A library built with two toolkits (`gtk-kde`, `win32-fallback`) has both
extensions, and each refuses its calls while the other runs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from mitsuami import raw
from mitsuami.raw import ffi, lib

from ._core import APP, NodeCore
from ._enums import Toolkit
from ._errors import check

type CData = Any

type NativeTweak = Callable[[int], object]


class _Native(NamedTuple):
    extension: str
    set_tweak: str  # The call that sets a tweak.
    callback: CData


def _natives() -> dict[Toolkit, _Native]:
    return {
        Toolkit.APPKIT: _Native(
            raw.MIMI_ROP_APPKIT_NATIVE_EXTENSION_NAME,
            "mimiSetAppKitTweakROP",
            lib.pymimi_cb_mimiAppKitTweakCallbackROP,
        ),
        Toolkit.WINUI: _Native(
            raw.MIMI_ROP_WINUI_NATIVE_EXTENSION_NAME,
            "mimiSetWinUiTweakROP",
            lib.pymimi_cb_mimiWinUiTweakCallbackROP,
        ),
        Toolkit.GTK: _Native(
            raw.MIMI_ROP_GTK_NATIVE_EXTENSION_NAME,
            "mimiSetGtkTweakROP",
            lib.pymimi_cb_mimiGtkTweakCallbackROP,
        ),
        Toolkit.QT: _Native(
            raw.MIMI_ROP_QT_NATIVE_EXTENSION_NAME,
            "mimiSetQtTweakROP",
            lib.pymimi_cb_mimiQtTweakCallbackROP,
        ),
        Toolkit.WIN32: _Native(
            raw.MIMI_ROP_WIN32_NATIVE_EXTENSION_NAME,
            "mimiSetWin32TweakROP",
            lib.pymimi_cb_mimiWin32TweakCallbackROP,
        ),
    }


def native_extensions() -> list[str]:
    """The native extensions this library has, which native tweaks need
    (`MIMI_ROP_gtk_native` on GTK): enable them in `run`
    (`extensions=[*mi.native_extensions()]`). A library with two toolkits
    has both, and the one the app runs on is used."""
    from ._instance import extensions

    have = extensions()
    return [n.extension for n in _natives().values() if n.extension in have]


def set_tweak(node: NodeCore, toolkit: Toolkit, tweak: NativeTweak | None) -> None:
    running = Toolkit(lib.mimiGetToolkit())
    if running != toolkit:
        return  # Another toolkit's: an app gives one for each.
    native = _natives().get(running)
    if native is None:
        raise RuntimeError(f"{running.name} has no native extension for tweaks yet")
    callback = ffi.NULL if tweak is None else native.callback
    result = getattr(lib, native.set_tweak)(node.handle, callback, ffi.NULL)
    if result == lib.MIMI_ERROR_FUNCTION_UNSUPPORTED:
        raise RuntimeError(
            f"a native tweak needs {native.extension}: enable it in "
            "run(extensions=[*mi.native_extensions()])"
        )
    check(result, native.set_tweak)
    node._native_tweak = tweak


def _run(node: CData, native: CData) -> None:
    found = NodeCore.from_handle(node)
    if found is None or found._native_tweak is None:
        return
    try:
        found._native_tweak(int(ffi.cast("uintptr_t", native)))
    except BaseException as error:
        # As a handler's: it ends the app, and run raises it.
        APP.fail(error)


@ffi.def_extern(name="pymimi_cb_mimiAppKitTweakCallbackROP")
def _on_appkit(node: CData, view: CData, user_data: CData) -> None:
    _run(node, view)


@ffi.def_extern(name="pymimi_cb_mimiWinUiTweakCallbackROP")
def _on_winui(node: CData, element: CData, user_data: CData) -> None:
    _run(node, element)


@ffi.def_extern(name="pymimi_cb_mimiGtkTweakCallbackROP")
def _on_gtk(node: CData, widget: CData, user_data: CData) -> None:
    _run(node, widget)


@ffi.def_extern(name="pymimi_cb_mimiQtTweakCallbackROP")
def _on_qt(node: CData, item: CData, user_data: CData) -> None:
    _run(node, item)


@ffi.def_extern(name="pymimi_cb_mimiWin32TweakCallbackROP")
def _on_win32(node: CData, hwnd: CData, user_data: CData) -> None:
    _run(node, hwnd)
