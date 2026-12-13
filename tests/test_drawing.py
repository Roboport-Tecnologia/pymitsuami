"""Drawn views: drawn when the platform needs a frame, and told of the
pointer."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import ui

import mitsuami as mi
from mitsuami import raw

RED = mi.Color.rgba(220, 40, 40)


def test_a_drawn_view_draws_and_hears_the_pointer() -> None:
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
        raw.mimiClickAtROP(view.handle, 5, 6)
        view.redraw()
        yield
        yield

    ui.run_steps(steps)
    assert sizes, "never drawn"
    # Its natural size; a column stretches it across.
    assert sizes[0].height == 60
    assert len(sizes) >= 2, "not drawn again"
    assert [kind for kind, _ in pointer] == [mi.PointerKind.DOWN, mi.PointerKind.UP]
    assert pointer[0][1] == mi.Point(5, 6)


def test_an_exception_while_drawing_ends_the_run() -> None:
    def draw(canvas: mi.Canvas, size: mi.Size) -> None:
        raise ValueError("can't draw")

    def steps() -> Iterator[None]:
        mi.Window("Test", mi.Column(mi.DrawnView(draw, size=(10, 10))), size=(200, 100))
        while True:
            yield

    with pytest.raises(ValueError, match="can't draw"):
        ui.run_steps(steps)
