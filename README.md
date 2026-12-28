# mitsuami for Python

Write a desktop app in Python, and each platform shows it with its own
controls: GTK 4 on Linux, or Kirigami in KDE Plasma, AppKit on macOS and
WinUI 3 on Windows. These are the Python bindings for
[mitsuami](https://github.com/Roboport-Tecnologia/mitsuami), on
[libmitsuami](https://github.com/Roboport-Tecnologia/libmitsuami), its C API
as one shared library.

```python
import mitsuami as mi


def build() -> None:
    clicks = 0
    label = mi.Text("Not clicked yet")
    button = mi.Button("Click me")

    @button.clicked.connect
    def count() -> None:
        nonlocal clicks
        clicks += 1
        label.text = f"Clicked {clicks} times"

    mi.Window(
        "Counter",
        mi.Column(label, button, gap=mi.Spacing.MD, padding=mi.Spacing.LG),
        size=(320, 0),
    )


mi.run("com.example.Counter", "Counter", build)
```

## Status

Nothing is released: there is no package on PyPI, and the API may still
change. You build it from source, as below. The test suite passes on GTK,
Kirigami, AppKit and WinUI, on an installed wheel too.

What isn't there yet:

- `async` and `await`. A request (a dialog, an alert, the clipboard) calls
  you back: `mi.open_files("Open").then(show)`.
- Writing an extension of your own with Python classes. It works on
  `mitsuami.raw`, the C API.

## Getting started

You need Python 3.12 or later, [uv](https://docs.astral.sh/uv/),
[Rust](https://rustup.rs) and a C compiler. On Linux, also the development
files of GTK 4.10 and libadwaita 1.4, or later.

Build libmitsuami, then a wheel with it inside:

```sh
git clone https://github.com/Roboport-Tecnologia/libmitsuami.git
git clone https://github.com/Roboport-Tecnologia/pymitsuami.git

cd libmitsuami
cargo build --release --locked -p libmitsuami -p libmitsuami-files -p mitsuami-extras-ffi

cd ../pymitsuami
uv run --group wheel scripts/build_wheel.py ../libmitsuami/target/release
```

Install the wheel in an environment of your app's, and run the counter:

```sh
cd ..
uv venv app
uv pip install --python app pymitsuami/dist/mitsuami-*.whl
uv run --no-project --python app python pymitsuami/examples/counter.py
```

The showcase has 48 pages, for the controls and what surrounds them. Run
`pymitsuami/examples/showcase` in the same way.

## What an app needs to run

| Platform | Needs |
|---|---|
| Linux | GTK 4.10 and libadwaita 1.4 or later, from the distribution |
| Linux, on Kirigami | Also Qt 6, Kirigami 6.13 or later and `qqc2-desktop-style`, and a libmitsuami built with its `gtk-kde` feature |
| macOS 11 or later | Nothing else |
| Windows 11 24H2 or later | The [Windows App Runtime](https://learn.microsoft.com/windows/apps/windows-app-sdk/downloads) 2.4 or later |

A wheel serves every Python from 3.12 on its platform. The tests have run on
x86-64 Linux and Windows, and on Apple silicon.

The binding loads the library the wheel brings. `MITSUAMI_LIBRARY` names
another file, and without either it takes the system's libmitsuami 1.x. It
never loads one from the working directory.

On macOS, the Python an app runs on decides which controls it gets. AppKit
draws macOS 26's only for a program linked against that SDK or a later one,
and the program is Python. Homebrew's Python 3.14 is. uv's 3.12 isn't, and
apps on it have the controls of earlier versions.
`otool -l <program> | grep -A4 LC_BUILD_VERSION` says which SDK one has. Look
at the program that runs (`lsof -p <pid>` names it), as Homebrew's `python`
starts another, the `Python.app` in its framework.

## What's in the package

- `mitsuami` is what you write an app with. Each control is a class, with its
  properties and events typed. A call that fails raises `MitsuamiError`.
  Lists, tables and trees show your own objects, and menus, dialogs,
  shortcuts, drag and drop, the tray, notifications and translations are
  here too.
- `mitsuami.extras` has the controls of
  [mitsuami-extras](https://github.com/Roboport-Tecnologia/mitsuami-extras).
- `mitsuami.testing` drives an app as its user does, through the platform's
  accessibility. A pytest plugin comes with it, whose `mitsuami_app` fixture
  runs an app inside a test. `tests/test_counter.py` tests the counter so.
- `mitsuami.raw` is the C API one to one, under the header's own names.
  libmitsuami's docs and C examples carry over line by line, as
  `examples/raw_counter.py` does.

mitsuami describes its C API in a registry, and `mitsuami-gen` writes the
raw layer and most of the classes from it. A control added to mitsuami gets
its class here when the registry is updated.
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) has the design and its
reasons.

### Why on the C API, not on Rust's with PyO3

A PyO3 module would link its own copy of mitsuami. Any other library in the
process that uses mitsuami, such as a plug-in, would then run against a
second core. Here everyone shares one libmitsuami, and a plug-in written in
any language works from Python.

The C API also has what generating a binding needs, a registry and a
versioned ABI. Rust's API is made of generics, closures and lifetimes, which
don't cross to Python, and has neither.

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

`tests/run-wheel.sh` installs the wheel in a new environment and runs the
tests on it. On macOS and Windows it opens windows on the desktop and
replaces the clipboard's text.

A Linux wheel to release is built from libmitsuami's release archive, which
its `packaging/release-linux.sh` makes. Unpack it, and give
`build_wheel.py` its `usr/local/lib`. Its Kirigami part runs on Qt 6.8 and
later. Built on a newer system, it runs only on that system's Qt and later.

The source package (`uv build --sdist`) has no library. Installing it
compiles the module, which needs a C compiler, and it runs on the system's
libmitsuami.

## License

MIT or Apache-2.0, at your option.
