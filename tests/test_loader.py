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


@linux
def test_an_unknown_search_path_is_walked(monkeypatch: pytest.MonkeyPatch) -> None:
    # Without /proc, os.environ may not be what ld.so read: walked.
    monkeypatch.setattr(_loader, "_startup_variable", lambda _: _loader._UNKNOWN)
    paths = _loader._system_paths("libmitsuami.so.1")
    assert paths
    assert all(Path(path).is_absolute() for path in paths)


@linux
def test_the_last_of_several_entries_is_ld_sos(tmp_path: Path) -> None:
    environ = tmp_path / "environ"
    environ.write_bytes(b"LD_LIBRARY_PATH=/opt/a\0HOME=/h\0LD_LIBRARY_PATH=/opt/b:\0")
    assert _loader._startup_variable("LD_LIBRARY_PATH", environ) == "/opt/b:"
    missing = tmp_path / "missing"
    assert _loader._startup_variable("LD_LIBRARY_PATH", missing) is _loader._UNKNOWN


def test_a_library_that_is_there_and_cant_load_says_why(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # A wheel's library without the system's GTK: not "not found".
    (tmp_path / _loader._names()[0]).write_bytes(b"not a library")
    monkeypatch.delenv("MITSUAMI_LIBRARY", raising=False)
    monkeypatch.setattr(_loader, "BUNDLED", tmp_path)
    monkeypatch.setattr(_loader, "_system_paths", lambda _: [])
    with pytest.raises(ImportError, match="can't load") as raised:
        _loader.find()
    assert _loader._names()[0] in str(raised.value)
    # None at all is still not found.
    monkeypatch.setattr(_loader, "BUNDLED", tmp_path / "none")
    with pytest.raises(ImportError, match="not found"):
        _loader.find()
