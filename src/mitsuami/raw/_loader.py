"""Finds libmitsuami and gives the compiled module its functions.

The library is the file MITSUAMI_LIBRARY names, else the library of this
API's major: first the copy bundled in the wheel, then the system's
(libmitsuami.so.1, libmitsuami.1.dylib, mitsuami.dll), then the
unversioned name a build leaves (libmitsuami.so, libmitsuami.dylib). One
is taken only if mimiGetApiVersion reports this API's major, and never
from the working directory. docs/ARCHITECTURE.md §4 says how.
"""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import sysconfig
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
    if sys.platform == "win32":
        # LoadLibraryEx as ctypes calls it (beside the executable and in the
        # system's folders, not on PATH) never looks in the working
        # directory.
        return [name]
    if sys.platform == "darwin":
        # macOS' dlopen tries the working directory for a bare name, so the
        # folders it would search are walked here, in its order.
        folders: list[str] = []
        for variable in ("DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH"):
            folders.extend(f for f in os.environ.get(variable, "").split(":") if f)
        if "DYLD_FALLBACK_LIBRARY_PATH" not in os.environ:
            folders.extend(["/opt/homebrew/lib", "/usr/local/lib", "/usr/lib"])
        return _absolute(folders, name)
    # Linux's dlopen looks in the working directory only for an empty or
    # relative entry of LD_LIBRARY_PATH (a trailing colon is one), as the
    # process started with it: ld.so read it then. Without one, a bare
    # name is the system's search. With one, the search is walked here:
    # the absolute entries, then ld.so's cache, then its default folders.
    search = _startup_variable("LD_LIBRARY_PATH")
    entries = re.split("[:;]", search) if search is not None and search != "" else []
    if search is not _UNKNOWN and all(Path(e).is_absolute() for e in entries):
        return [name]
    multiarch = sysconfig.get_config_var("MULTIARCH") or ""
    defaults = [f"/lib/{multiarch}", f"/usr/lib/{multiarch}"] if multiarch else []
    defaults += ["/lib64", "/usr/lib64", "/lib", "/usr/lib"]
    return [*_absolute(entries, name), *_cached(name), *_absolute(defaults, name)]


def _absolute(folders: list[str], name: str) -> list[str]:
    return [str(Path(folder, name)) for folder in folders if Path(folder).is_absolute()]


# What `_startup_variable` gives when it can't tell: the search is then
# walked, as for an unsafe one.
_UNKNOWN: str = "\0unknown"


def _startup_variable(
    name: str, environ_file: Path = Path("/proc/self/environ")
) -> str | None:
    """An environment variable as the process started with it, which is
    what the dynamic loader read: its last entry, as ld.so takes the last
    of several. `_UNKNOWN` where /proc can't be read, as os.environ may
    have changed since."""
    try:
        environ = environ_file.read_bytes()
    except OSError:
        return _UNKNOWN
    prefix = os.fsencode(name) + b"="
    value = None
    for entry in environ.split(b"\0"):
        if entry.startswith(prefix):
            value = os.fsdecode(entry[len(prefix) :])
    return value


def _cached(name: str) -> list[str]:
    """Where ld.so's cache says `name` is (`ldconfig -p`), by full path."""
    for ldconfig in ("/sbin/ldconfig", "/usr/sbin/ldconfig", "/usr/bin/ldconfig"):
        if not Path(ldconfig).exists():
            continue
        try:
            listing = subprocess.run(
                [ldconfig, "-p"], capture_output=True, check=True, env={}
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            return []
        paths = []
        for line in os.fsdecode(listing).splitlines():
            soname, _, path = line.strip().partition(" => ")
            if soname.split(" ", 1)[0] == name and Path(path).is_absolute():
                paths.append(path)
        return paths
    return []


def _major(library: ctypes.CDLL) -> int | None:
    try:
        function = library.mimiGetApiVersion
    except AttributeError:
        return None
    function.restype = ctypes.c_uint64
    function.argtypes = []
    version = int(function())
    return (version >> 48) & 0xFFFF


def _open(path: str, refused: list[str]) -> ctypes.CDLL | None:
    """The library at `path`, or None with why added to `refused`."""
    try:
        return ctypes.CDLL(path)
    except OSError as error:
        # Windows' message leaves the file's name as a literal %1.
        why = str(error)
        refused.append(why if path in why else f"{path}: {why}")
        return None


def find() -> tuple[ctypes.CDLL, str]:
    """The library and where it came from, or ImportError saying why none
    would do."""
    refused: list[str] = []
    explicit = os.environ.get("MITSUAMI_LIBRARY")
    # Set but empty is unset, as mitsuamia reads it.
    if explicit is not None and explicit != "":
        library = _open(explicit, refused)
        if library is None:
            raise ImportError(f"MITSUAMI_LIBRARY: can't load {refused[0]}")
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
        file = os.sep in candidate
        if file and not Path(candidate).exists():
            continue
        # A bare name's failure is mostly that there is none; a file that is
        # there and can't load says what it lacks (GTK, for the wheel's).
        library = _open(candidate, refused if file else [])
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
    if refused:
        needs = (
            " It needs the system's GTK 4 and libadwaita."
            if sys.platform == "linux"
            else ""
        )
        raise ImportError(
            f"libmitsuami {MAJOR}.x can't load: {'; '.join(refused)}.{needs}"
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
