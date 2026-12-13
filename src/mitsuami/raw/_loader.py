"""Finds libmitsuami and gives the compiled module its functions.

The library is the file MITSUAMI_LIBRARY names, else the library of this
API's major: first the copy bundled in the wheel, then the system's
(libmitsuami.so.1, libmitsuami.1.dylib, mitsuami.dll), then the
unversioned name a build leaves (libmitsuami.so, libmitsuami.dylib). One
is taken only if mimiGetApiVersion reports this API's major, and never
from the working directory. docs/ARCHITECTURE.md §3 says why.
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from mitsuami._mimi import ffi, lib

from ._api import API_VERSION, CORE_FUNCTIONS

MAJOR = API_VERSION[0]

# Where the wheel puts its copy: scripts that build wheels copy it here.
BUNDLED = Path(__file__).parent.parent / "_lib"


def _names() -> list[str]:
    if sys.platform == "win32":
        return ["mitsuami.dll"]
    if sys.platform == "darwin":
        return [f"libmitsuami.{MAJOR}.dylib", "libmitsuami.dylib"]
    return [f"libmitsuami.so.{MAJOR}", "libmitsuami.so"]


def _system_paths(name: str) -> list[str]:
    """Where the system's search would find `name`, without the working
    directory."""
    if sys.platform != "darwin":
        # dlopen on Linux and LoadLibraryEx as ctypes calls it on Windows
        # (beside the executable and in the system's folders, not on PATH)
        # never look in the working directory.
        return [name]
    # macOS' dlopen tries the working directory for a bare name, so the
    # folders it would search are walked here, in its order.
    folders: list[str] = []
    for variable in ("DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH"):
        folders.extend(f for f in os.environ.get(variable, "").split(":") if f)
    if "DYLD_FALLBACK_LIBRARY_PATH" not in os.environ:
        folders.extend(["/opt/homebrew/lib", "/usr/local/lib", "/usr/lib"])
    return [str(Path(folder, name)) for folder in folders if Path(folder).is_absolute()]


def _major(library: ctypes.CDLL) -> int | None:
    try:
        function = library.mimiGetApiVersion
    except AttributeError:
        return None
    function.restype = ctypes.c_uint64
    function.argtypes = []
    version = int(function())
    return (version >> 48) & 0xFFFF


def _open(path: str) -> ctypes.CDLL | None:
    try:
        return ctypes.CDLL(path)
    except OSError:
        return None


def find() -> tuple[ctypes.CDLL, str]:
    """The library and where it came from, or ImportError saying why none
    would do."""
    explicit = os.environ.get("MITSUAMI_LIBRARY")
    # Set but empty is unset, as mitsuamia reads it.
    if explicit is not None and explicit != "":
        library = _open(explicit)
        if library is None:
            raise ImportError(f"MITSUAMI_LIBRARY: can't load {explicit}")
        major = _major(library)
        if major != MAJOR:
            raise ImportError(
                f"MITSUAMI_LIBRARY: {explicit} is libmitsuami {major}.x, "
                f"but these bindings are for {MAJOR}.x"
            )
        return library, explicit

    candidates = [str(BUNDLED / name) for name in _names()]
    for name in _names():
        candidates.extend(_system_paths(name))
    others: list[str] = []
    for candidate in candidates:
        if os.sep in candidate and not Path(candidate).exists():
            continue
        library = _open(candidate)
        if library is None:
            continue
        major = _major(library)
        if major == MAJOR:
            return library, candidate
        others.append(f"{candidate} (API {major})")
    if others:
        raise ImportError(
            f"no libmitsuami {MAJOR}.x found; other majors: {', '.join(others)}"
        )
    raise ImportError(
        f"libmitsuami {MAJOR}.x not found: install it, or set MITSUAMI_LIBRARY "
        "to its file"
    )


def load() -> tuple[ctypes.CDLL, str]:
    """Finds the library and fills the module's table with its core
    functions. A function it lacks (a library of an older minor) stays
    MIMI_ERROR_FUNCTION_UNSUPPORTED."""
    library, path = find()
    addresses = []
    for name in CORE_FUNCTIONS:
        try:
            function = getattr(library, name)
        except AttributeError:
            addresses.append(ffi.NULL)
            continue
        address = ctypes.cast(function, ctypes.c_void_p).value
        addresses.append(ffi.cast("void *", address or 0))
    table = ffi.new("void *[]", addresses)
    lib.pymimi_load_core(table)
    return library, path
