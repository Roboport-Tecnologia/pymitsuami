"""Drawn views: drawn when the platform needs a frame, and told of the
pointer."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

import mitsuami as mi
from mitsuami import raw
from mitsuami import testing as t

RED = mi.Color.rgba(220, 40, 40)


def test_a_drawn_view_draws_and_hears_the_pointer(
    mitsuami_app: Callable[..., None],
) -> None:
    sizes: list[mi.Size] = []
    pointer: list[tuple[mi.PointerKind, mi.Point]] = []

    def draw(canvas: mi.Canvas, size: mi.Size) -> None:
        sizes.append(size)
        canvas.rect((0, 0, size.width, size.height), RED, corner_radius=4)
        canvas.ellipse((10, 10, 20, 20), mi.Color.of_semantic(mi.SemanticColor.LABEL))
        canvas.path(
            mi.VectorPath()
            .move_to(0, 0)
            .line_to(40, 0)
            .cubic_to((40, 20), (20, 40), (0, 40))
            .close(),
            RED,
            stroke_width=2,
        )

    def steps() -> Iterator[None]:
        view = mi.DrawnView(draw, size=(80, 60))
        view.pointer.connect(lambda kind, at: pointer.append((kind, at)))
        mi.Window("Test", mi.Column(view), size=(200, 100))
        yield
        yield
        t.click_at(view, (5, 6))
        view.redraw()
        yield
        yield

    mitsuami_app(steps)
    assert sizes, "never drawn"
    # Its natural size; a column stretches it across.
    assert sizes[0].height == 60
    assert len(sizes) >= 2, "not drawn again"
    assert [kind for kind, _ in pointer] == [mi.PointerKind.DOWN, mi.PointerKind.UP]
    assert pointer[0][1] == mi.Point(5, 6)


def test_an_exception_while_drawing_ends_the_run(
    mitsuami_app: Callable[..., None],
) -> None:
    def draw(canvas: mi.Canvas, size: mi.Size) -> None:
        raise ValueError("can't draw")

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Column(mi.DrawnView(draw, size=(10, 10))), size=(200, 100))
        while True:
            yield

    with pytest.raises(ValueError, match="can't draw"):
        mitsuami_app(steps)


def test_a_path_is_packed_as_its_c_elements() -> None:
    # A path is kept as MimiPathElement's bytes: read back as C reads them.
    path = (
        mi.VectorPath().move_to(1, 2).cubic_to((3, 4), mi.Point(5, 6), (7, 8)).close()
    )
    elements = raw.ffi.from_buffer("MimiPathElement[]", path._data)
    assert len(elements) == path._count == 3
    assert [e.verb for e in elements] == [
        mi.PathVerb.MOVE_TO,
        mi.PathVerb.CUBIC_TO,
        mi.PathVerb.CLOSE,
    ]
    cubic = [(p.x, p.y) for p in elements[1].points]
    assert cubic == [(3, 4), (5, 6), (7, 8)]
    assert (elements[0].points[0].x, elements[0].points[0].y) == (1, 2)
