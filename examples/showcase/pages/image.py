"""Image: mitsuami's examples/image.rs.

- Images from pixels (at 1× and at 2×) and from a file, at their own
  size.
- Live pixels: an image the app draws again as a slider moves, as a
  preview does.
- A playground: fit a picture into a frame of another shape.
- A raw platform setting (a native tweak): a different one on each
  platform, since each has its own.
"""

# ruff: noqa: RUF001, RUF002, RUF003 (Rust's captions say 1× and 2×)

from __future__ import annotations

import ctypes
import math
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import mitsuami as mi
from showcase.common import (
    Tweak,
    caption,
    gtk,
    needs,
    objc,
    per_toolkit,
    qt_set,
    section,
    tweaked,
    windows_tweak,
)
from showcase.common import page as page_of

type Rgba = tuple[int, int, int, int]


def checkerboard(width: int, height: int, square: int, a: Rgba, b: Rgba) -> bytes:
    """A checkerboard of `square`-pixel squares, opaque, so premultiplied
    as it is."""
    pa, pb = bytes(a), bytes(b)
    return b"".join(
        pa if (x // square + y // square) % 2 == 0 else pb
        for y in range(height)
        for x in range(width)
    )


def rings(size: int, phase: float) -> bytes:
    """Rings around the middle, `phase` turning them."""
    middle = size / 2
    out = bytearray()
    for y in range(size):
        for x in range(size):
            distance = math.hypot(x - middle, y - middle)
            wave = (math.sin(distance / 6 - phase) + 1) / 2
            out += bytes((int(40 + 200 * wave), 80, int(240 - 200 * wave), 255))
    return bytes(out)


def png(width: int, height: int, rgba: bytes) -> bytes:
    """An RGBA PNG of these pixels (not premultiplied)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(
        b"\0" + rgba[y * width * 4 : (y + 1) * width * 4] for y in range(height)
    )
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def file() -> Path:
    """A PNG, blue on the left and red on the right, written out: Rust's is
    built in (tests/assets/blue-red-20x10.png); this one is made here, to
    the same pixels. Linux's temporary folder is shared by every user, who
    could plant a link at this name, so there it goes in the user's cache
    folder; macOS's and Windows' are per user."""
    if sys.platform in ("darwin", "win32"):
        folder = Path(tempfile.gettempdir())
    else:
        cache = os.environ.get("XDG_CACHE_HOME", "")
        folder = Path(cache) if os.path.isabs(cache) else Path.home() / ".cache"
    path = folder / "mitsuami-example-blue-red-20x10.png"
    folder.mkdir(parents=True, exist_ok=True)
    row = bytes((0, 0, 255, 255)) * 10 + bytes((255, 0, 0, 255)) * 10
    path.write_bytes(png(20, 10, row * 10))
    return path


def pixels_image(
    label: str, width: int, height: int, rgba: bytes, scale: float = 1
) -> mi.Image:
    image = mi.Image(label=label)
    image.set_pixels(width, height, rgba, scale)
    return image


def labelled(image: mi.Image, text: str) -> mi.Column:
    return mi.Column(
        image, caption(text), gap=mi.Spacing.XS, align_items=mi.Align.START
    )


def gallery() -> mi.Node:
    blue = (40, 90, 200, 255)
    light = (240, 240, 240, 255)
    board = checkerboard(64, 64, 8, blue, light)
    return section(
        "At their own size",
        mi.Row(
            labelled(pixels_image("Pixels at 1×", 64, 64, board), "64 px at 1×"),
            # Half the points, each pixel its own on a 2× display.
            labelled(pixels_image("Pixels at 2×", 64, 64, board, 2), "64 px at 2×"),
            labelled(mi.Image(label="A PNG file", file=file()), "A PNG file"),
            gap=mi.Spacing.LG,
            align_items=mi.Align.END,
        ),
    )


def live() -> mi.Node:
    """Pixels the app makes again whenever what they show changes."""
    image = pixels_image("Rings", 96, 96, rings(96, 0))
    phase = mi.Slider(label="Phase", grow=1)
    phase.set_range(0, 100)
    phase.number_changed.connect(
        lambda value: image.set_pixels(96, 96, rings(96, value / 10))
    )
    return section(
        "Live pixels",
        mi.Row(image, phase, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def playground() -> mi.Node:
    """A picture in a wide frame, fitted as chosen."""
    fits = [mi.ImageFit.CONTAIN, mi.ImageFit.STRETCH]
    board = checkerboard(64, 64, 8, (200, 60, 60, 255), (240, 240, 240, 255))
    image = pixels_image("Fitted", 64, 64, board)
    image.width = 240
    image.height = 80
    fit = mi.Select(label="Fit", options=["Contain", "Stretch"], selected=0)
    fit.selection_changed.connect(lambda i: setattr(image, "fit", fits[i]))
    return section(
        "Try it",
        mi.Row(mi.Text("Fit"), fit, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
        image,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native image view."""
    tweak = per_toolkit(
        macos=needs(
            "objc",
            Tweak(
                # NSImageFramePhoto.
                lambda view: objc(view).setImageFrameStyle_(1),
                "AppKit: imageFrameStyle photo draws a photo's frame and shadow "
                "around it.",
            ),
        ),
        gtk=Tweak(
            # GTK_CONTENT_FIT_COVER.
            lambda widget: gtk("gtk_picture_set_content_fit", ctypes.c_int)(widget, 2),
            "GTK: content-fit cover fills the frame, cropping what doesn't fit.",
        ),
        kde=needs(
            "PySide6",
            Tweak(
                qt_set(smooth=False),
                "Qt Quick: smooth off scales it pixel by pixel, sharp edges and all.",
            ),
        ),
        windows=windows_tweak(
            "WinUI: Stretch UniformToFill fills the frame, cropping what doesn't fit."
        ),
    )
    board = checkerboard(24, 12, 4, (30, 30, 30, 255), (250, 200, 40, 255))
    image = pixels_image("Tweaked", 24, 12, board)
    image.width = 192
    image.height = 64
    return section("A platform option", tweaked(image, tweak), caption(tweak.about))


def page() -> mi.Node:
    return page_of(gallery(), live(), playground(), platform_option())
