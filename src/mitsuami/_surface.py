"""GPU surfaces' native surfaces, for whatever renders into them.

The binding names no renderer: an app takes a surface's platform and its
native handles (a Wayland display and surface, an X11 window, an `NSView`,
an `HWND`) and gives them to the one it chose, wgpu, Vulkan, OpenGL or
Skia, as each of those takes a window's. Each platform's handles come from
its surface extension, which the app enables (`surface_extensions()`).
"""

from __future__ import annotations

import warnings
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final, override

from mitsuami import raw
from mitsuami.raw import ffi, lib

from ._core import NodeCore
from ._enums import SurfacePlatform
from ._errors import check
from ._values import Rect, SurfaceSize

type CData = Any


def _address(pointer: CData) -> int:
    return int(ffi.cast("uintptr_t", pointer))


@dataclass(frozen=True, slots=True)
class WaylandSurface:
    """A `wl_display *` and its `wl_surface *`, as addresses."""

    display: int
    surface: int


@dataclass(frozen=True, slots=True)
class XlibSurface:
    """An Xlib `Display *`, as an address, and its `Window`."""

    display: int
    window: int


@dataclass(frozen=True, slots=True)
class XcbSurface:
    """An `xcb_connection_t *`, as an address, and its `xcb_window_t`."""

    connection: int
    window: int


@dataclass(frozen=True, slots=True)
class AppKitSurface:
    """An `NSView *`, as an address: a Metal layer goes on it."""

    view: int


@dataclass(frozen=True, slots=True)
class Win32Surface:
    """An `HWND` and its `HINSTANCE`, as addresses."""

    hwnd: int
    hinstance: int


type SurfaceHandles = (
    WaylandSurface | XlibSurface | XcbSurface | AppKitSurface | Win32Surface
)


@dataclass(frozen=True, slots=True)
class _Platform:
    extension: str
    getter: str
    struct: str
    structure_type: str
    read: Callable[[CData], SurfaceHandles]


_PLATFORMS: Final = {
    SurfacePlatform.WAYLAND: _Platform(
        raw.MIMI_ROP_WAYLAND_SURFACE_EXTENSION_NAME,
        "mimiGetWaylandSurfaceROP",
        "MimiWaylandSurfaceROP",
        "MIMI_TYPE_WAYLAND_SURFACE_ROP",
        lambda h: WaylandSurface(_address(h.display), _address(h.surface)),
    ),
    SurfacePlatform.XLIB: _Platform(
        raw.MIMI_ROP_XLIB_SURFACE_EXTENSION_NAME,
        "mimiGetXlibSurfaceROP",
        "MimiXlibSurfaceROP",
        "MIMI_TYPE_XLIB_SURFACE_ROP",
        lambda h: XlibSurface(_address(h.display), int(h.window)),
    ),
    SurfacePlatform.XCB: _Platform(
        raw.MIMI_ROP_XCB_SURFACE_EXTENSION_NAME,
        "mimiGetXcbSurfaceROP",
        "MimiXcbSurfaceROP",
        "MIMI_TYPE_XCB_SURFACE_ROP",
        lambda h: XcbSurface(_address(h.connection), int(h.window)),
    ),
    SurfacePlatform.APPKIT: _Platform(
        raw.MIMI_ROP_APPKIT_SURFACE_EXTENSION_NAME,
        "mimiGetAppKitSurfaceROP",
        "MimiAppKitSurfaceROP",
        "MIMI_TYPE_APP_KIT_SURFACE_ROP",
        lambda h: AppKitSurface(_address(h.view)),
    ),
    SurfacePlatform.WIN32: _Platform(
        raw.MIMI_ROP_WIN32_SURFACE_EXTENSION_NAME,
        "mimiGetWin32SurfaceROP",
        "MimiWin32SurfaceROP",
        "MIMI_TYPE_WIN32_SURFACE_ROP",
        lambda h: Win32Surface(_address(h.hwnd), _address(h.hinstance)),
    ),
}


def surface_extensions() -> list[str]:
    """The surface extensions this library has, one per platform its native
    surfaces may be (Wayland and X11 on Linux): enable them in `run`
    (`extensions=[*mi.surface_extensions()]`) for `GpuSurface.acquire` to
    give their handles. Which one a surface is shows as it's acquired."""
    from ._instance import extensions

    have = extensions()
    return [p.extension for p in _PLATFORMS.values() if p.extension in have]


class NativeSurface:
    """A GPU surface's native surface, held for a renderer: its platform,
    its handles, and its size now. It stays alive until `release()` (or the
    end of a `with` block), after its node or the app is gone too, so
    release it once what was made on it is gone. Not when this object goes:
    a renderer holds only its handles, which would point at a freed
    surface. Dropped unreleased, it warns (ResourceWarning) and the native
    surface stays to the process's end. Any thread may use it: a render
    thread reads `size` before each frame."""

    def __init__(self, handle: CData, platform: SurfacePlatform) -> None:
        self._handle = handle
        self.platform = platform
        """Which platform's native surface it is."""
        self.handles = _read_handles(handle, platform)
        """Its native handles, for the renderer."""
        self._unreleased = weakref.finalize(self, _dropped, platform)

    @property
    def size(self) -> SurfaceSize:
        """Its size now, kept current as the platform lays it out."""
        size = ffi.new("MimiSurfaceSize *")
        check(lib.mimiGetSurfaceSize(self._handle, size), "mimiGetSurfaceSize")
        return SurfaceSize._from_c(size[0])

    @property
    def handle(self) -> CData:
        """The C API's `MimiSurface`, for mitsuami.raw calls."""
        return self._handle

    def release(self) -> None:
        """Lets the native surface go: it goes with its last holder.
        Releasing it again does nothing."""
        if self._unreleased.detach() is not None:
            check(lib.mimiReleaseSurface(self._handle), "mimiReleaseSurface")

    def __enter__(self) -> NativeSurface:
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()

    @override
    def __repr__(self) -> str:
        return f"NativeSurface({self.platform.name}, {self.handles!r})"


def _dropped(platform: SurfacePlatform) -> None:
    warnings.warn(
        f"a {platform.name} NativeSurface was dropped unreleased: its native "
        "surface stays to the process's end. release() it once what renders "
        "on it is gone.",
        ResourceWarning,
        stacklevel=1,
    )


def _read_handles(surface: CData, platform: SurfacePlatform) -> SurfaceHandles:
    native = _PLATFORMS.get(platform)
    if native is None:
        raise RuntimeError(f"no handles for a {platform.name} surface here")
    handles = ffi.new(
        f"{native.struct} *", {"type": getattr(lib, native.structure_type)}
    )
    result = getattr(lib, native.getter)(surface, handles)
    if result == lib.MIMI_ERROR_FUNCTION_UNSUPPORTED:
        raise RuntimeError(
            f"a {platform.name} surface's handles need {native.extension}: "
            "enable it in run(extensions=[*mi.surface_extensions()])"
        )
    check(result, native.getter)
    return native.read(handles)


def acquire(node: NodeCore) -> NativeSurface:
    surface = ffi.new("MimiSurface *")
    check(lib.mimiAcquireSurface(node.handle, surface), "mimiAcquireSurface")
    platform = ffi.new("MimiSurfacePlatform *")
    try:
        check(
            lib.mimiGetSurfacePlatform(surface[0], platform),
            "mimiGetSurfacePlatform",
        )
        return NativeSurface(surface[0], SurfacePlatform(int(platform[0])))
    except BaseException:
        lib.mimiReleaseSurface(surface[0])
        raise


def set_text_cursor(node: NodeCore, rect: Rect | None) -> None:
    value = ffi.NULL if rect is None else ffi.new("MimiRect2Df *", rect._c())
    check(lib.mimiSetTextCursor(node.handle, value), "mimiSetTextCursor")
