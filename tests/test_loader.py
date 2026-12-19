"""Finding the library: never from the working directory."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from mitsuami.raw import _loader

linux = pytest.mark.skipif(sys.platform != "linux", reason="Linux's search")


@linux
def test_a_search_path_of_absolute_folders_is_the_systems(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_loader, "_startup_variable", lambda _: "/opt/a:/opt/b")
    assert _loader._system_paths("libmitsuami.so.1") == ["libmitsuami.so.1"]


@linux
@pytest.mark.parametrize("search", ["/opt/a:", ":/opt/a", "/opt/a::/opt/b", "lib"])
def test_a_search_path_naming_the_working_directory_is_walked(
    monkeypatch: pytest.MonkeyPatch, search: str
) -> None:
    # An empty or relative entry is the working directory to dlopen: the
    # loader then loads by full path, from absolute folders only.
    monkeypatch.setattr(_loader, "_startup_variable", lambda _: search)
    paths = _loader._system_paths("libmitsuami.so.1")
    assert paths
    assert all(Path(path).is_absolute() for path in paths)
    assert paths[0] == "/opt/a/libmitsuami.so.1" or search == "lib"
