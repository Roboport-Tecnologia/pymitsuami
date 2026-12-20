"""The showcase: every page opens, in the showcase's window, without a
library error or an exception."""

from __future__ import annotations

import importlib.util
from collections.abc import Callable, Iterator

import pytest

import mitsuami as mi
from showcase.__main__ import showcase
from showcase.pages import EXAMPLES


@pytest.mark.parametrize("title", [e.title for e in EXAMPLES])
def test_a_page_opens(mitsuami_app: Callable[..., None], title: str) -> None:
    example = next(e for e in EXAMPLES if e.title == title)
    if importlib.util.find_spec(f"showcase.pages.{example.module}") is None:
        pytest.skip(f"{example.module} isn't ported yet")
    warnings: list[mi.DebugMessage] = []

    def steps() -> Iterator[None]:
        showcase(title)
        yield
        yield

    mi.messages.connect(warnings.append)
    try:
        mitsuami_app(
            steps, extensions=[*mi.native_extensions(), *mi.surface_extensions()]
        )
    finally:
        mi.messages.disconnect(warnings.append)
    # The library warns of what's allowed and probably a mistake.
    assert [str(w) for w in warnings] == []
