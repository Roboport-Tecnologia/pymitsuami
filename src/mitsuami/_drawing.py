"""Drawn widgets: a control the app draws, with the canvas' rectangles,
ellipses and paths, in colours that may be the platform's own."""

from __future__ import annotations

import functools
import struct
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Unpack, override

from mitsuami.raw import ffi, lib

from ._core import APP, KIND_CLASSES, NodeCore, verify_access
from ._enums import DrawnActionFlags, PathVerb
from ._errors import check
from ._nodes import _DrawnView, _DrawnViewOptions
from ._values import Color, Point, Rect, Size

type CData = Any


# A MimiPathElement as its bytes: the verb, then three points' x and y.
# A path is packed as it's built, so drawing it converts nothing.
_ELEMENT: struct.Struct = struct.Struct("=i6f")
assert _ELEMENT.size == ffi.sizeof("MimiPathElement")
assert ffi.offsetof("MimiPathElement", "points") == 4
_MOVE_TO: int = int(PathVerb.MOVE_TO)
_LINE_TO: int = int(PathVerb.LINE_TO)


@dataclass
class VectorPath:
    """Lines and curves, from a first `move_to`."""

    _data: bytearray = field(default_factory=bytearray)
    _count: int = 0

    def move_to(self, x: float, y: float) -> VectorPath:
        self._data += _ELEMENT.pack(_MOVE_TO, x, y, 0.0, 0.0, 0.0, 0.0)
        self._count += 1
        return self

    def line_to(self, x: float, y: float) -> VectorPath:
        # A chart's thousands of points come here: packed straight away.
        self._data += _ELEMENT.pack(_LINE_TO, x, y, 0.0, 0.0, 0.0, 0.0)
        self._count += 1
        return self

    def cubic_to(
        self,
        control1: Point | tuple[float, float],
        control2: Point | tuple[float, float],
        end: Point | tuple[float, float],
    ) -> VectorPath:
        """A cubic Bézier curve through two control points to `end`."""
        return self._add(PathVerb.CUBIC_TO, control1, control2, end)

    def close(self) -> VectorPath:
        return self._add(PathVerb.CLOSE)

    def _add(self, verb: PathVerb, *points: Point | tuple[float, float]) -> VectorPath:
        xy: list[float] = []
        for point in points:
            if isinstance(point, Point):
                xy += (point.x, point.y)
            else:
                x, y = point
                xy += (x, y)
        xy += [0.0] * (6 - len(xy))
        self._data += _ELEMENT.pack(int(verb), *xy)
        self._count += 1
        return self


@functools.lru_cache(maxsize=256)
def _color(color: Color) -> CData:
    return ffi.new("MimiColor *", color._c())


def _c(color: Color) -> CData:
    """A colour's C value: the same for a frozen colour, so kept."""
    return _color(color)[0]


class Canvas:
    """What a drawn view draws on, only while its draw function runs."""

    def __init__(self, canvas: CData) -> None:
        self._canvas = canvas
        # Filled for each shape: a frame draws many, each read in its call.
        self._box: CData = ffi.new("MimiRect2Df *")

    def _fill(self, rect: Rect | tuple[float, float, float, float]) -> CData:
        box = self._box
        if isinstance(rect, Rect):
            x, y, width, height = rect.x, rect.y, rect.width, rect.height
        else:
            x, y, width, height = rect
        box.offset.x = x
        box.offset.y = y
        box.extent.width = width
        box.extent.height = height
        return box

    def rect(
        self,
        rect: Rect | tuple[float, float, float, float],
        color: Color,
        *,
        corner_radius: float = 0,
        stroke_width: float = 0,
    ) -> None:
        """A rectangle, filled in `color`, or with `stroke_width` above 0 its
        outline that wide."""
        check(
            lib.mimiCanvasDrawRect(
                self._canvas, self._fill(rect), corner_radius, _c(color), stroke_width
            ),
            "mimiCanvasDrawRect",
        )

    def ellipse(
        self,
        rect: Rect | tuple[float, float, float, float],
        color: Color,
        *,
        stroke_width: float = 0,
    ) -> None:
        """The ellipse inside `rect`, filled or its outline."""
        check(
            lib.mimiCanvasDrawEllipse(
                self._canvas, self._fill(rect), _c(color), stroke_width
            ),
            "mimiCanvasDrawEllipse",
        )

    def path(self, path: VectorPath, color: Color, *, stroke_width: float = 0) -> None:
        """A path, filled or its outline."""
        elements = ffi.from_buffer("MimiPathElement[]", path._data)
        check(
            lib.mimiCanvasDrawPath(
                self._canvas, path._count, elements, _c(color), stroke_width
            ),
            "mimiCanvasDrawPath",
        )


type DrawFunction = Callable[[Canvas, Size], object]


class DrawnView(_DrawnView):
    """A control the app draws: `draw` is called with a canvas and the size
    to draw at whenever the platform needs a frame (its size or the
    platform's look changed, or `redraw()`). It may only draw then. `size`
    is its natural size, which its layout may change; `actions` are what
    assistive technology may ask of it (`accessibility_action`)."""

    def __init__(
        self,
        draw: DrawFunction,
        *,
        size: Size | tuple[float, float],
        actions: DrawnActionFlags = DrawnActionFlags.NONE,
        **options: Unpack[_DrawnViewOptions],
    ) -> None:
        instance = verify_access()
        info = ffi.new(
            "MimiDrawnCreateInfo *",
            {
                "type": lib.MIMI_TYPE_DRAWN_CREATE_INFO,
                "size": Size.of(size)._c(),
                "actionFlags": int(actions),
                "pfnDraw": lib.pymimi_cb_mimiDrawCallback,
            },
        )
        drawn = ffi.new("MimiNode *")
        check(lib.mimiCreateDrawn(instance, info, drawn), "mimiCreateDrawn")
        self._draw: DrawFunction | None = draw
        super().__init__(drawn[0])
        self._configure(options)

    _draw: DrawFunction | None = None

    @override
    def _adopted(self) -> None:
        self._draw = None


@ffi.def_extern(name="pymimi_cb_mimiDrawCallback")
def _on_draw(node: CData, canvas: CData, size: CData, user_data: CData) -> None:
    drawn = NodeCore.from_handle(node)
    if not isinstance(drawn, DrawnView) or drawn._draw is None:
        return
    try:
        drawn._draw(Canvas(canvas), Size._from_c(size))
    except BaseException as error:
        # As a handler's: it ends the app, and run raises it.
        APP.fail(error)


KIND_CLASSES[lib.MIMI_NODE_KIND_DRAWN] = DrawnView
