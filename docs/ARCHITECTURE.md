# Architecture

## 1. Goals

Python apps on every desktop platform with each platform's native controls
(GTK 4 or Kirigami on Linux, AppKit on macOS, WinUI 3 on Windows), through
mitsuami. The model is mitsuamia, the C# bindings: the same layers and
rules, written in Python.

## 2. Layers

```
 Python app
 ──────────────────────────
 mitsuami                  a class per node kind, properties, events,
                           exceptions, the app's thread
 ──────────────────────────
 mitsuami.raw              mimi*, one to one, the header's own names
 mitsuami._mimi            the compiled module under it (cffi)
 ──────────────────────────
 libmitsuami               core, platform extensions, mitsuami-extras
```

**On libmitsuami, not PyO3.** A PyO3 module would link its own copy of
mitsuami, so any other library in the process that uses mitsuami (an
app's extension, bemtvi's editor) would run against a second core. Through
libmitsuami everyone shares one `libmitsuami.so.1`. Extensions come
through `mimiGetInstanceProcAddr` with a registry fragment each, so a
generator binds them with nothing written per extension. The C API has a
registry to generate from and a versioned ABI (mitsuami-ffi's DESIGN.md
§15); the Rust API is an alpha full of generics, with neither. And the
wheel needs no Rust toolchain to build.

**Both layers are generated** from the registry, as libmitsuami's C
helpers and `mitsuami.hpp` are. `scripts/update-registry.sh` copies
`registry/` and the ABI's headers (`include/mitsuami/`) from a libmitsuami
build or install, then runs mitsuami-gen (`gen/`). The generated files are
committed, and `tests/run.sh` (and a pre-commit hook) fail when they're
stale. What a wrapper may do comes from registry facts, never from names.

### 2.1 mitsuami.raw

The C API one to one: `from mitsuami.raw import *` and
`mimiCreateNode(instance, info, node)` reads as in C, so mitsuami-ffi's docs
and C examples carry over line by line. `examples/raw_counter.py` is
libmitsuami's `counter.c` on it.

- Structs, handles and pointers are cffi's: `ffi.new("MimiNodeCreateInfo
  *", {...})`, `ffi.new("MimiNode *")`. Their type is `CData`, which is
  `Any` to the type checker: their fields are C's, which no Python type
  describes. Integers, floats and strings are typed.
- What a struct points to (a string, an array, a chained struct) must stay
  referenced while the library reads it, as in C: cffi frees an
  `ffi.new` once nothing refers to it.
- Every enum value and constant is a `Final` with the registry's value. The
  header's macros (`MIMI_MAKE_VERSION`, `MIMI_SUCCEEDED`…) are written by
  hand; its inline helpers (`mimiLengthSpacing`, `mimiEdgesAll`…) are
  generated from the registry's `<helpers>`.
- `MIMI_NULL_HANDLE` is `ffi.NULL`, as cffi spells a null pointer. `utf8()`
  reads a string the library gave.
- A function pointer is `ffi.callback("PFN_mimiEventCallback", f)`, as a C
  app passes its function. An exception in it doesn't reach C: cffi prints
  it and returns zero. The Pythonic layer does better (§5).
- `mimiCreateInstance` is wrapped by hand: once the instance is made, it
  takes the functions of the extensions the create info enabled from it.

## 3. Calling C

**cffi, out-of-line API mode, linking nothing.** `ffi/build.py` compiles
`mitsuami._mimi` against `include/mitsuami/` from a cdef and a C source
mitsuami-gen writes:

- The cdef is the registry's: cffi can't read the header's macros or its
  inline helpers, so it doesn't read the header.
- The C source includes the header and defines a static wrapper per
  command, calling through a table of function pointers, typed by the
  header's own `PFN_*`. `#define mimiCreateNode pymimi_mimiCreateNode`
  after each makes cffi's code call the wrapper. A wrapper whose pointer is
  NULL returns `MIMI_ERROR_FUNCTION_UNSUPPORTED`, as the library does for an
  extension not enabled.
- So the compiler checks the cdef's prototypes against the header, and
  cffi checks each struct's layout and each constant's value against what
  the compiler saw, when the binding first uses it. `tests/test_raw.py`
  uses them all, so a registry and a header that disagree fail there.
  Tried: a wrong field width and a wrong constant both fail (2026-12-13).
- The module imports no symbol of libmitsuami, so the loader (§4) chooses
  the library: the core's functions come from its exports, an extension's
  from `mimiGetInstanceProcAddr` once an instance enabled it (asking for
  one it didn't enable is a mistake the messenger reports). A function an
  older minor lacks stays unsupported, and that library refuses the
  instance anyway (DESIGN.md §10).
- Built with `py_limited_api`, so one wheel per platform serves every
  Python from 3.12 (`[tool.distutils.bdist_wheel] py-limited-api`).
- Handles are declared as pointers: the binding supports 64-bit targets
  only, where the header makes them pointers. Every desktop target is.

Not ABI mode (`ffi.dlopen`, no compiler): it leaves every layout unchecked.
Not ctypes: the same, and slower.

cffi releases the GIL around every call into C and takes it again in a
callback, so `mimiRunInstance` doesn't hold it while the loop waits, and
other Python threads run.

## 4. Finding the library

`mitsuami/raw/_loader.py`, as mitsuamia's resolver:

1. `MITSUAMI_LIBRARY`, if set: that file, or an ImportError.
2. Else the library of this API's major, first the copy bundled in the
   wheel (`mitsuami/_lib/`), then the system's (`libmitsuami.so.1`,
   `libmitsuami.1.dylib`, `mitsuami.dll`), then the unversioned name a
   build leaves (`libmitsuami.so`, `libmitsuami.dylib`).
3. One found by search is taken only if `mimiGetApiVersion` reports this
   major; an unversioned name may be another's. The error names the
   others it found.
4. Never from the working directory. Linux's `dlopen` and Windows'
   `LoadLibraryEx` as ctypes calls it (beside the executable and the
   system's folders, not PATH) don't look there. macOS' `dlopen` does for a
   bare name, so there the loader walks `DYLD_LIBRARY_PATH`, then
   `DYLD_FALLBACK_LIBRARY_PATH` or its defaults (with Homebrew's
   `/opt/homebrew/lib`), and loads by full path.

The package records the API version it was generated for
(`mitsuami.raw.API_VERSION`, from the registry's
`MIMI_CURRENT_API_VERSION`).

## 5. Callbacks, threads and the loop

Decided so far, for the Pythonic layer to build on:

- **Exceptions never cross into C.** A callback catches what its code
  raises, ends the run (`mimiRequestExit`) and the run raises it again when
  `mimiRunInstance` returns. `tests/test_raw_counter.py` does it by hand.
- **An event's strings live only during the callback,** so they're copied.
- **The Pythonic layer's callbacks are cffi's `extern "Python"`**, one per
  `PFN_*` type, generated: static C functions, not closures, which need no
  writable and executable memory (hardened macOS) and are faster.
- **Threads:** one instance per process, and every call on its thread but
  those the registry marks `thread="any"`. Other threads reach it through
  `mimiPostEvent`: the Pythonic layer gives a way to run a function there
  and get its result.

Still to decide: how asyncio and the UI loop share the thread. Run mode
gives the thread to the platform; embedded mode with `mimiPumpEvents` lets
a host loop drive it, but WinUI has no embedded mode, so the answer must
work in run mode on Windows.

## 6. What the registry doesn't say yet

Nothing known now.

## 7. Distribution

- **Name:** `mitsuami` on PyPI, free when checked (2026-12-13).
- **Python 3.12 and later.** The limited-API wheel built for 3.12 serves
  every later one, and the typed layer uses 3.12's `type` statements and
  generics. Development runs on 3.12 (`.python-version`) so the minimum is
  what's tested.
- **Wheels,** one per platform, with libmitsuami in `mitsuami/_lib/`.
  libmitsuami is pinned exactly: it's a binary inside the wheel. To work
  out: auditwheel would graft GTK and Qt into a Linux wheel, which must
  use the system's toolkit, so they're excluded; delocate on macOS.

## 8. Plan

1. The repository, its rules and this document. (Done, 2026-12-13.)
2. The registry copy script and the generator of the raw layer: cdef, C
   source, constants, functions, helpers. (Done, 2026-12-13.)
3. The loader and the raw counter, run under Broadway and clicked through
   `MIMI_ROP_testing`. (Done, 2026-12-13.)
4. The Pythonic layer: a class per kind, events, exceptions, the Pythonic
   counter.
5. Extensions: extras' and testing's classes, and mitsuami-gen's app mode,
   for an app's own extension from its fragment.
6. The pytest plugin on `MIMI_ROP_testing`, then wheels.
