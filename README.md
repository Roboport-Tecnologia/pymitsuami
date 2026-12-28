# mitsuami for Python

Python apps on every desktop platform with each platform's native
controls: GTK 4 or Kirigami on Linux, AppKit on macOS, WinUI 3 on Windows.
These are the Python bindings for [mitsuami](https://github.com/Roboport-Tecnologia/mitsuami),
on libmitsuami, its C API as one shared library. They mirror mitsuamia, the
C# bindings: the same layers and rules.

Work in progress: both layers run the counter, and every control made by
`mimiCreateNode` has its class, with requests, menus, drawn views, lists,
tables and trees.
`docs/ARCHITECTURE.md` has the design and the plan.

## Layers

```
 Python app
 ──────────────────────────
 mitsuami                  a class per node kind, properties, events,
                           exceptions, the app's thread
 ──────────────────────────
 mitsuami.raw              mimi*, one to one, the header's own names
 ──────────────────────────
 libmitsuami               core, platform extensions, mitsuami-extras
```

- **mitsuami.raw** is the C API one to one, so mitsuami-ffi's docs and C
  examples carry over line by line. `examples/raw_counter.py` is
  libmitsuami's `counter.c` on it.
- **mitsuami** is what people write: a class per node kind, with that
  kind's properties and events as the registry gives them. Setters raise
  `MitsuamiError` for a failed call, bitmasks are `enum.IntFlag`s, paths
  are `pathlib.Path`s, a request is something to await, and everything is
  typed.

Both layers are generated from mitsuami's registry, which describes the
API for code generation. So are extensions: the platforms' native and
surface ones, mitsuami-extras', `MIMI_ROP_testing`, and an app's own,
whose raw layer the `mitsuami-gen` CLI writes from its registry fragment.

### Why libmitsuami, not PyO3

- **One core per process.** A PyO3 module would link its own copy of
  mitsuami, and any other library in the process that uses mitsuami (an
  app's extension, bemtvi's editor) would run against a second core.
  Everyone shares one `libmitsuami.so.1`.
- **Extensions come free.** Their calls go through
  `mimiGetInstanceProcAddr`, and each ships a registry fragment, so the
  generator binds them with nothing written by hand for each.
- **The registry and the ABI.** The C API has a registry to generate from
  and a versioned ABI with compatibility rules. The Rust API is an alpha
  full of generics, closures and lifetimes, with neither.
- **Packaging.** A wheel carries libmitsuami and Python code. Building it
  needs no Rust toolchain per platform and per Python version.

## Requirements

- Python 3.12 or later. One wheel per platform serves them all.
- libmitsuami of this API's major (1.x). The binding takes the file
  `MITSUAMI_LIBRARY` names, else the copy in the wheel, else the
  system's (`libmitsuami.so.1`, `libmitsuami.1.dylib`, `mitsuami.dll`). It
  never loads one from the working directory.

On macOS, the Python an app runs on decides which controls it gets: AppKit
draws macOS 26's only for a program linked against its SDK or a later one,
and the program is Python. Homebrew's Python 3.14 is; uv's 3.12 isn't, and
apps on it have the controls of earlier versions.
`otool -l <program> | grep -A4 LC_BUILD_VERSION` says which SDK one has: look
at the program that runs (`lsof -p <pid>` names it), as Homebrew's `python`
starts another, the `Python.app` in its framework.

## Developing

The project uses [uv](https://docs.astral.sh/uv/). Building the module
needs a C compiler; it compiles against the headers in `include/`, so it
needs no libmitsuami installed. Running needs one: the tests use Linux's
`gtk-kde` library, which links GTK 4 and libadwaita, not Qt, and loads
its Kirigami shim only when an app starts on Kirigami. Build it in a
libmitsuami checkout (Qt 6's and Kirigami's development files are needed
to build the shim):

```sh
cargo build --release -p libmitsuami -p libmitsuami-files -p mitsuami-extras-ffi --no-default-features --features extras,gtk-kde
```

```sh
uv sync                    # builds the module, installs the tools
pre-commit install         # ruff and ty, from the lock
MITSUAMI_LIBRARY=../libmitsuami/target/release/libmitsuami.so tests/run.sh
MITSUAMI_BACKEND=kirigami QT_QPA_PLATFORM=offscreen \
    MITSUAMI_LIBRARY=../libmitsuami/target/release/libmitsuami.so tests/run.sh
```

`tests/run.sh` checks the generated files are fresh, formats, lints,
type-checks and runs pytest. On Linux it runs the tests on a private
Broadway display (`gtk4-broadwayd`), so no window opens on the desktop.
The library has both toolkits, and `run.sh` asks for GTK
(`MITSUAMI_BACKEND=gtk`) unless told otherwise: the second run is the same
library on Kirigami, offscreen.

To take a newer registry, from a libmitsuami build or install:

```sh
scripts/update-registry.sh ../libmitsuami/target/release/share/mitsuami/registry
scripts/update-registry.sh "$(pkg-config --variable=registrydir mitsuami)"
```

It copies the registry and the ABI's headers and regenerates the bindings.
Then `uv sync --reinstall-package mitsuami` compiles the module again.

To build a wheel with the library in it, and test it as installed:

```sh
uv run --group wheel scripts/build_wheel.py ../libmitsuami/target/release
tests/run-wheel.sh dist/mitsuami-*.whl
```

A Linux wheel uses the system's GTK 4 and libadwaita, which a user installs
from their distribution, and a Windows one the Windows App Runtime, which
they install too, on Windows 11 24H2 or later. A Linux wheel to release is built from libmitsuami's release
archive (`packaging/release-linux.sh` there), unpacked: give its
`usr/local/lib`. Its Kirigami shim takes Qt 6.8 and later, where one built
on a newer system takes only that system's Qt and later.

The source package (`uv build --sdist`) has no library: installing it
compiles the module, which needs a C compiler, and it runs on the system's
libmitsuami.

## License

MIT or Apache-2.0, at your option.
