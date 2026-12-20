"""mitsuami.unhandled_exception: a handler's exception, kept from the
platform's loop."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

import mitsuami as mi


def test_a_connected_hook_takes_a_handlers_exception_and_the_app_goes_on(
    mitsuami_app: Callable[..., None],
) -> None:
    caught: list[Exception] = []
    steps_run: list[int] = []

    def hook(error: Exception) -> None:
        caught.append(error)

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        yield
        steps_run.append(1)
        raise LookupError("a bug")
        yield  # pragma: no cover

    mi.unhandled_exception.connect(hook)
    try:
        mitsuami_app(steps)
    finally:
        mi.unhandled_exception.disconnect(hook)
    assert [type(e) for e in caught] == [LookupError]


def test_a_hook_that_raises_ends_the_app(mitsuami_app: Callable[..., None]) -> None:
    def hook(error: Exception) -> None:
        raise RuntimeError("the hook failed too") from error

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        yield
        raise LookupError("a bug")

    mi.unhandled_exception.connect(hook)
    try:
        with pytest.raises(RuntimeError, match="the hook failed too"):
            mitsuami_app(steps)
    finally:
        mi.unhandled_exception.disconnect(hook)


def test_system_exit_ends_the_app_even_with_a_hook(
    mitsuami_app: Callable[..., None],
) -> None:
    caught: list[Exception] = []

    def steps() -> Iterator[None]:
        mi.Window("Test", size=(200, 100))
        yield
        raise SystemExit(3)

    mi.unhandled_exception.connect(caught.append)
    try:
        with pytest.raises(SystemExit):
            mitsuami_app(steps)
    finally:
        mi.unhandled_exception.disconnect(caught.append)
    assert caught == []
