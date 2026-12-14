"""mitsuami's C API, one to one, under the header's own names.

    from mitsuami.raw import *

and `mimiCreateNode(instance, info, node)` reads as it does in C, so
mitsuami-ffi's documentation and C examples carry over line by line.
Structs are cffi's: `ffi.new("MimiNodeCreateInfo *", {...})`. A string or
array a struct points to must stay referenced while the library reads it,
as in C: keep the `ffi.new("char[]", ...)` in a variable.

Importing this loads libmitsuami (mitsuami.raw._loader says where from)
and raises ImportError if no library of this API's major is found.
"""

from __future__ import annotations

from typing import Final

from mitsuami._mimi import ffi as ffi
from mitsuami._mimi import lib as lib

from . import _loader
from ._api import *  # noqa: F403
from ._api import CData as CData
from ._api import mimiCreateInstance as _mimiCreateInstance
from ._api import mimiDestroyInstance as _mimiDestroyInstance

library, library_path = _loader.load()

#: The null handle: what C's MIMI_NULL_HANDLE is, as cffi has it.
MIMI_NULL_HANDLE: Final = ffi.NULL


def MIMI_MAKE_VERSION(major: int, minor: int, patch: int) -> int:
    """A version from its parts."""
    return ((major & 0xFFFF) << 48) | ((minor & 0xFFFF) << 32) | (patch & 0xFFFFFFFF)


def MIMI_VERSION_MAJOR(version: int) -> int:
    return (version >> 48) & 0xFFFF


def MIMI_VERSION_MINOR(version: int) -> int:
    return (version >> 32) & 0xFFFF


def MIMI_VERSION_PATCH(version: int) -> int:
    return version & 0xFFFFFFFF


#: The API these bindings were generated for.
MIMI_CURRENT_API_VERSION: Final = MIMI_MAKE_VERSION(*API_VERSION)  # noqa: F405


def MIMI_SUCCEEDED(result: int) -> bool:
    """Whether a result succeeded, with something to know or not."""
    return result >= 0


def MIMI_FAILED(result: int) -> bool:
    """Whether a result failed: the call changed nothing."""
    return result < 0


def MIMI_UNQUALIFIED_SUCCESS(result: int) -> bool:
    """Whether a result is MIMI_SUCCESS itself."""
    return result == 0


# Replaces the generated binding, which the star import brought.
def mimiCreateInstance(createInfo: CData, instance: CData, /) -> int:
    """Makes the instance, as the C call does, then takes the functions of
    the extensions it enabled from it (mimiGetInstanceProcAddr): until
    then theirs return MIMI_ERROR_FUNCTION_UNSUPPORTED."""
    result = _mimiCreateInstance(createInfo, instance)
    if result >= 0:
        names = createInfo.enabledExtensionNames
        for i in range(createInfo.enabledExtensionCount):
            lib.pymimi_load_extension(instance[0], names[i])
    return result


# Replaces the generated binding, as mimiCreateInstance's does.
def mimiDestroyInstance(instance: CData, /) -> int:
    """Destroys the instance, as the C call does, then forgets the functions
    of its extensions: theirs return MIMI_ERROR_FUNCTION_UNSUPPORTED again.
    They were that instance's (mimiGetInstanceProcAddr), and the next may
    not enable them."""
    result = _mimiDestroyInstance(instance)
    lib.pymimi_unload_extensions()
    return result


def utf8(string: CData) -> str:
    """A NUL-terminated UTF-8 string the library gave (an event's text, a
    two-call buffer) as Python's. Not for a path, which is the platform's
    encoding (path="true" in the registry)."""
    if string == ffi.NULL:
        return ""
    data = ffi.string(string)
    assert isinstance(data, bytes)
    return data.decode()
