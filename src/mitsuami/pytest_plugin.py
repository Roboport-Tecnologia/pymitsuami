"""mitsuami's pytest plugin, which pytest loads where mitsuami is installed
(its `pytest11` entry point): a fixture that runs an app through a test's
steps, and checks that an app's tests leave nothing running.

    def test_counts(mitsuami_app):
        def steps():
            button = mi.Button("Count")
            window = mi.Window("Test", button)
            yield
            testing.activate(button)
            ...

        mitsuami_app(steps)

`--mitsuami-collect-often` runs the collector often (every 50
allocations), to find a node freed while the library still has it.
"""

from __future__ import annotations

import gc
from collections.abc import Callable, Iterator, Sequence

import pytest

from . import testing


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--mitsuami-collect-often",
        action="store_true",
        help="run the garbage collector every 50 allocations (mitsuami)",
    )


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("--mitsuami-collect-often"):
        gc.set_threshold(50, 2, 2)


@pytest.fixture
def mitsuami_app() -> Iterator[Callable[..., None]]:
    """Runs an app through a test's steps (`testing.run_steps`): its first
    yield once the app is ready, the next at each tick, the app ending
    after the last. No app may be left running after the test."""

    def run(
        steps: Callable[[], Iterator[None]],
        extensions: Sequence[str] = (),
        *,
        scripted: bool = False,
    ) -> None:
        testing.run_steps(steps, extensions, scripted=scripted)

    yield run
    from ._core import running

    assert not running(), "an app is still running after the test"
