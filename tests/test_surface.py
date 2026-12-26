"""GPU surfaces: their native surface for a renderer of the app's choice.

Broadway and Qt's offscreen platform have no GPU surface: these run on a
compositor, a headless sway in tests/run-wayland.sh.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import os
from collections.abc import Callable, Iterator

import pytest

import mitsuami as mi
from mitsuami import raw
from mitsuami import testing as t

pytestmark = pytest.mark.skipif(
    os.environ.get("GDK_BACKEND") == "broadway"
    or os.environ.get("QT_QPA_PLATFORM") == "offscreen",
    reason="no GPU surface on Broadway or Qt offscreen: run on a compositor",
)


def test_a_surface_gives_its_native_handles(mitsuami_app: Callable[..., None]) -> None:
    kinds = {
        mi.SurfacePlatform.WAYLAND: mi.WaylandSurface,
        mi.SurfacePlatform.XLIB: mi.XlibSurface,
        mi.SurfacePlatform.XCB: mi.XcbSurface,
        mi.SurfacePlatform.APPKIT: mi.AppKitSurface,
        mi.SurfacePlatform.WIN32: mi.Win32Surface,
    }
    seen: list[object] = []

    def steps() -> Iterator[None]:
        view = mi.GpuSurface(label="Scene", width=160, height=120)
        sizes: list[mi.SurfaceSize] = []
        view.ready.connect(sizes.append)
        mi.Window("Test", mi.Column(view), size=(200, 160))
        yield from t.until(lambda: sizes)
        with view.acquire() as native:
            seen.append(kinds.get(native.platform) is type(native.handles))
            handles = native.handles
            # The display's or the window's, by platform.
            seen.append(dataclasses.astuple(handles)[0] != 0)
            # WinUI gives it some milliseconds after `ready`.
            yield from t.until(lambda: native.size.width > 0)
            seen.append(native.size.width > 0 and native.size.height > 0)
        view.set_text_cursor((10, 10, 2, 16))
        view.set_text_cursor(None)
        yield

    mitsuami_app(steps, extensions=mi.surface_extensions())
    assert seen == [True, True, True]


def test_a_surface_dropped_unreleased_stays_and_warns(
    mitsuami_app: Callable[..., None],
) -> None:
    # A renderer holds only the handles: dropping the object mustn't free
    # the native surface under it.
    seen: list[object] = []

    def steps() -> Iterator[None]:
        view = mi.GpuSurface(label="Scene", width=160, height=120)
        sizes: list[mi.SurfaceSize] = []
        view.ready.connect(sizes.append)
        mi.Window("Test", mi.Column(view), size=(200, 160))
        yield from t.until(lambda: sizes)
        native = view.acquire()
        handle = native.handle
        # Nothing else references it: it goes as the name does.
        with pytest.warns(ResourceWarning, match="dropped unreleased"):
            del native
        size = raw.ffi.new("MimiSurfaceSize *")
        seen.append(raw.lib.mimiGetSurfaceSize(handle, size))
        raw.lib.mimiReleaseSurface(handle)
        yield

    mitsuami_app(steps, extensions=mi.surface_extensions())
    assert seen == [raw.lib.MIMI_SUCCESS]


def test_a_surfaces_handles_need_its_extension(
    mitsuami_app: Callable[..., None],
) -> None:
    errors: list[str] = []

    def steps() -> Iterator[None]:
        view = mi.GpuSurface(label="Scene", width=160, height=120)
        ready: list[object] = []
        view.ready.connect(ready.append)
        mi.Window("Test", mi.Column(view), size=(200, 160))
        yield from t.until(lambda: ready)
        with pytest.raises(RuntimeError) as caught:
            view.acquire()
        errors.append(str(caught.value))
        yield

    mitsuami_app(steps)
    assert len(errors) == 1
    assert "mi.surface_extensions()" in errors[0]


def test_the_showcase_page_renders_with_wgpu(mitsuami_app: Callable[..., None]) -> None:
    # The showcase's GPU page, which hands the surface to wgpu-py: frames
    # come. The package names no renderer; the showcase's group has it.
    if importlib.util.find_spec("wgpu") is None:
        pytest.skip("the showcase's GPU page needs wgpu-py: uv sync --group showcase")
    from showcase.pages import gpu_surface

    seen: list[object] = []

    def steps() -> Iterator[None]:
        window = mi.Window("GPU surface", gpu_surface.page(), size=(480, 360))
        yield from t.until(
            lambda: (
                bool(gpu_surface.RENDERERS) and gpu_surface.RENDERERS[-1].frames >= 10
            ),
            ticks=200,
        )
        seen.append(gpu_surface.RENDERERS[-1].frames >= 10)
        # Its last window gone, the app ends.
        window.destroy()
        yield

    mitsuami_app(steps, extensions=mi.surface_extensions())
    # The view went with the app: drawing stopped, the surface was let go.
    assert seen == [True]
    assert gpu_surface.RENDERERS[-1].stop.is_set()
