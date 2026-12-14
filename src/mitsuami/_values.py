"""Values the API passes whole: lengths, edges, colours, points, sizes.

Each converts to the C struct as cffi takes it (a dict) and from the one
the library gave.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ._enums import LengthUnit, SemanticColor, Spacing

type CData = Any


@dataclass(frozen=True, slots=True)
class Length:
    """A length: in points, one of the platform's spacings, a percentage of
    the container's, or a fraction of a grid's free space."""

    unit: LengthUnit
    value: float = 0.0

    @staticmethod
    def points(points: float) -> Length:
        return Length(LengthUnit.POINTS, points)

    @staticmethod
    def spacing(spacing: Spacing) -> Length:
        return Length(LengthUnit.SPACING, float(spacing))

    @staticmethod
    def percent(percent: float) -> Length:
        return Length(LengthUnit.PERCENT, percent)

    @staticmethod
    def fr(fraction: float) -> Length:
        """A fraction of a grid's free space: grid tracks only."""
        return Length(LengthUnit.FR, fraction)

    @staticmethod
    def auto() -> Length:
        """As the layout decides."""
        return Length(LengthUnit.AUTO)

    @staticmethod
    def max_content() -> Length:
        """The node's natural size."""
        return Length(LengthUnit.MAX_CONTENT)

    @staticmethod
    def min_content() -> Length:
        """Its content's least size: a grid track's, at either end."""
        return Length(LengthUnit.MIN_CONTENT)

    @staticmethod
    def vw(percent: float) -> Length:
        """A percentage of the window's content's width."""
        return Length(LengthUnit.VW, percent)

    @staticmethod
    def vh(percent: float) -> Length:
        """A percentage of the window's content's height."""
        return Length(LengthUnit.VH, percent)

    @staticmethod
    def vmin(percent: float) -> Length:
        """A percentage of the window's content's smaller side."""
        return Length(LengthUnit.VMIN, percent)

    @staticmethod
    def vmax(percent: float) -> Length:
        """A percentage of the window's content's larger side."""
        return Length(LengthUnit.VMAX, percent)

    @staticmethod
    def em(em: float) -> Length:
        """In the node's font size."""
        return Length(LengthUnit.EM, em)

    @staticmethod
    def rem(rem: float) -> Length:
        """In the platform's body font size."""
        return Length(LengthUnit.REM, rem)

    @staticmethod
    def of(value: LengthLike) -> Length:
        """A spacing as its length, a number as points."""
        if isinstance(value, Length):
            return value
        if isinstance(value, Spacing):
            return Length.spacing(value)
        return Length.points(float(value))

    def _c(self) -> dict[str, object]:
        return {"unit": int(self.unit), "value": self.value}

    @staticmethod
    def _from_c(c: CData) -> Length:
        return Length(LengthUnit(c.unit), float(c.value))


type LengthLike = Length | Spacing | float


@dataclass(frozen=True, slots=True)
class Edges:
    """A length per side; start and end follow the text's direction."""

    top: Length
    end: Length
    bottom: Length
    start: Length

    @staticmethod
    def all(value: LengthLike) -> Edges:
        length = Length.of(value)
        return Edges(length, length, length, length)

    @staticmethod
    def symmetric(vertical: LengthLike, horizontal: LengthLike) -> Edges:
        v, h = Length.of(vertical), Length.of(horizontal)
        return Edges(v, h, v, h)

    @staticmethod
    def sides(
        *,
        top: LengthLike = 0,
        end: LengthLike = 0,
        bottom: LengthLike = 0,
        start: LengthLike = 0,
    ) -> Edges:
        """Each side by name, the others 0: `Edges.sides(start=Spacing.LG)`."""
        return Edges(
            Length.of(top), Length.of(end), Length.of(bottom), Length.of(start)
        )

    @staticmethod
    def of(value: EdgesLike) -> Edges:
        """One length on every side, unless it's edges already."""
        return value if isinstance(value, Edges) else Edges.all(value)

    def _c(self) -> dict[str, object]:
        return {
            "top": self.top._c(),
            "end": self.end._c(),
            "bottom": self.bottom._c(),
            "start": self.start._c(),
        }

    @staticmethod
    def _from_c(c: CData) -> Edges:
        return Edges(
            Length._from_c(c.top),
            Length._from_c(c.end),
            Length._from_c(c.bottom),
            Length._from_c(c.start),
        )


type EdgesLike = Edges | LengthLike


@dataclass(frozen=True, slots=True)
class Track:
    """A grid's row or column: as small as `min`, as large as `max`."""

    min: Length
    max: Length

    @staticmethod
    def fr(fraction: float = 1) -> Track:
        """A share of the grid's free space, from its content's least size:
        CSS's `1fr`."""
        length = Length.fr(fraction)
        return Track(length, length)

    @staticmethod
    def max_content() -> Track:
        """As large as its largest content."""
        length = Length.max_content()
        return Track(length, length)

    @staticmethod
    def min_content() -> Track:
        """As small as its content can be."""
        length = Length.min_content()
        return Track(length, length)

    @staticmethod
    def of(value: Track | LengthLike) -> Track:
        """A length as a track that's always that long."""
        if isinstance(value, Track):
            return value
        length = Length.of(value)
        return Track(length, length)

    def _c(self) -> dict[str, object]:
        return {"min": self.min._c(), "max": self.max._c()}

    @staticmethod
    def _from_c(c: CData) -> Track:
        return Track(Length._from_c(c.min), Length._from_c(c.max))


@dataclass(frozen=True, slots=True)
class GridPlacement:
    """Where a grid's child goes, as CSS places it: from a line (1 is the
    first; negative counts from the end; 0 is automatic), across `span`
    tracks."""

    start: int = 0
    span: int = 1

    @staticmethod
    def of(value: GridPlacement | int) -> GridPlacement:
        return value if isinstance(value, GridPlacement) else GridPlacement(value)

    def _c(self) -> dict[str, object]:
        return {"start": self.start, "span": self.span}

    @staticmethod
    def _from_c(c: CData) -> GridPlacement:
        return GridPlacement(int(c.start), int(c.span))


@dataclass(frozen=True, slots=True)
class Color:
    """A colour: one of the platform's own (`semantic`), which follow dark
    mode, high contrast and the accent, or a fixed one."""

    r: int = 0
    g: int = 0
    b: int = 0
    a: int = 255
    semantic: SemanticColor = field(default=SemanticColor.NONE)

    @staticmethod
    def rgba(r: int, g: int, b: int, a: int = 255) -> Color:
        return Color(r, g, b, a)

    @staticmethod
    def of_semantic(semantic: SemanticColor) -> Color:
        return Color(0, 0, 0, 0, semantic)

    @property
    def hex(self) -> str:
        """`#rrggbb`, its alpha left out."""
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"

    def _c(self) -> dict[str, object]:
        return {
            "semantic": int(self.semantic),
            "r": self.r,
            "g": self.g,
            "b": self.b,
            "a": self.a,
        }

    @staticmethod
    def _from_c(c: CData) -> Color:
        return Color(int(c.r), int(c.g), int(c.b), int(c.a), SemanticColor(c.semantic))


@dataclass(frozen=True, slots=True)
class Point:
    x: float
    y: float

    @staticmethod
    def of(value: Point | tuple[float, float]) -> Point:
        return value if isinstance(value, Point) else Point(*value)

    def _c(self) -> dict[str, object]:
        return {"x": self.x, "y": self.y}

    @staticmethod
    def _from_c(c: CData) -> Point:
        return Point(float(c.x), float(c.y))


@dataclass(frozen=True, slots=True)
class Size:
    width: float
    height: float

    @staticmethod
    def of(value: Size | tuple[float, float]) -> Size:
        return value if isinstance(value, Size) else Size(*value)

    def _c(self) -> dict[str, object]:
        return {"width": self.width, "height": self.height}

    @staticmethod
    def _from_c(c: CData) -> Size:
        return Size(float(c.width), float(c.height))


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @staticmethod
    def of(value: Rect | tuple[float, float, float, float]) -> Rect:
        return value if isinstance(value, Rect) else Rect(*value)

    def _c(self) -> dict[str, object]:
        return {
            "offset": {"x": self.x, "y": self.y},
            "extent": {"width": self.width, "height": self.height},
        }

    @staticmethod
    def _from_c(c: CData) -> Rect:
        return Rect(
            float(c.offset.x),
            float(c.offset.y),
            float(c.extent.width),
            float(c.extent.height),
        )


@dataclass(frozen=True, slots=True)
class SurfaceSize:
    """A GPU surface's size in pixels, and its pixels per point."""

    width: int
    height: int
    scale: float

    @staticmethod
    def _from_c(c: CData) -> SurfaceSize:
        return SurfaceSize(int(c.width), int(c.height), float(c.scale))
