# pymitsuami

Python bindings for mitsuami, on libmitsuami's C API (`mimi*`). The
repositories it works with:

- `../mitsuami`, branch `c-api`: the core and the C API (mitsuami-ffi),
  designed in `crates/mitsuami-ffi/DESIGN.md`, with its registry.
- `../mitsuami-extras`, branch `c-header`: extra widgets, the extension
  `MIMI_ROP_extras`.
- `../libmitsuami`, branch `main`: the C API as one shared library, its
  packaging (CMake, Meson, make, pkg-config) and its C and C++ wrappers,
  generated from the registry as this project's layers are (`gen/` there
  is the reference for which registry facts drive what). A build puts the
  headers in `target/<profile>/include/mitsuami/` and the registry in
  `target/<profile>/share/mitsuami/registry/`; an install gives the
  registry's folder as `pkg-config --variable=registrydir mitsuami`. The
  API is 1.0.0, so the soname is `libmitsuami.so.1` (`libmitsuami.1.dylib`,
  `mitsuami.dll`).
- `../mitsuamia`: the C# bindings. This project mirrors its layers and
  rules (its `docs/ARCHITECTURE.md`).

`docs/ARCHITECTURE.md` has the design, what's decided and why, and what
the registry doesn't say yet.

Other sessions own those repositories: work only in this one. A fact the
binding needs that the registry lacks, or a gap in the C API, goes to
mitsuami-agent, which decides on them (ListAgents finds it), with the case
and a proposal. What's the library's own (its build, its packaging, a move
of its lock) goes to libmitsuami-agent. Don't guess and don't patch around it. List it in
`docs/ARCHITECTURE.md` §6 meanwhile.

## Layout

- `registry/`, `include/mitsuami/`: the registry and the ABI's headers,
  copied from a libmitsuami build or install by
  `scripts/update-registry.sh`. Never edited here.
- `gen/`: mitsuami-gen, the generator (a uv workspace member, and the
  `mitsuami-gen` CLI). It writes `ffi/cdef.h`, `ffi/source.c` and
  `src/mitsuami/raw/_api.py{,i}`.
- `ffi/build.py`: cffi's build of `mitsuami._mimi`, from what the generator
  wrote, against `include/`.
- `src/mitsuami/raw/`: the C API one to one. `_loader.py` finds the library.
- `src/mitsuami/`: the Pythonic layer. `_enums.py` and `_nodes.py` are
  generated (`gen/src/mitsuami_gen/api_writer.py`), and so is a module per
  extension that makes controls (`extras.py`, `extension_writer.py`);
  `_core.py`, `_app.py`,
  `_classes.py`, `_features.py` and the rest are hand-written.
- `examples/`: the counter, on each layer, and the showcase. The tests run
  them.
- `scripts/build_wheel.py`: a wheel with libmitsuami in it, from a build or
  an install of it (`docs/ARCHITECTURE.md` §7).
- `HANDOFF.md`, when there is one: a session's notes for the next, local
  and ignored by git. What's worth keeping goes in the docs.

## Rules

- Generated files (`ffi/cdef.h`, `ffi/source.c`, `src/mitsuami/raw/_api.*`,
  `src/mitsuami/_enums.py`, `src/mitsuami/_nodes.py`,
  `src/mitsuami/extras.py`) are never edited by
  hand: change the generator. What a generated wrapper
  may do comes from registry facts (`kinds=`, `made=`, `kind=`,
  `answer=`, `bitvalues=`, `path=`, `default`, `parent=`, `reparents=`,
  `mirrors=`, `<helpers>`, the return type), never from names.
- After changing the generator or the registry, run `uv run --package
  mitsuami-gen mitsuami-gen`, then `uv sync --reinstall-package mitsuami`,
  which compiles the module again.
- Run `tests/run.sh` with `MITSUAMI_LIBRARY` set (a libmitsuami build,
  Linux's `gtk-kde` library, which links GTK and not Qt and loads its
  Kirigami shim as an app starts on it: `cargo build --release -p libmitsuami -p libmitsuami-files -p mitsuami-extras-ffi --no-default-features --features extras,gtk-kde` in `../libmitsuami`,
  without changing it). It
  checks the generated files are fresh, formats, lints, type-checks, and
  runs pytest on a private Broadway display (`gtk4-broadwayd`).
  `tests/run-wayland.sh` runs pytest on a private headless sway instead,
  for GPU surfaces, which Broadway lacks; with `uv sync --group showcase`
  the showcase's GPU page renders too, with wgpu-py.
- `tests/run-wheel.sh <wheel>` runs the tests on an installed wheel, or on
  the source package. On macOS and Windows it opens windows on the desktop
  and replaces the clipboard's text: keep the screen unlocked.
- UI tests use `MIMI_ROP_testing` (v5): it finds nodes by role, text,
  label or test id, reads their accessibility state, and sends input
  through the platform. Its calls are primitives: waiting, settling and
  re-finding are this binding's helpers, shipped as a pytest plugin. Each
  counter (`examples/`) is run and clicked by a test. `run.sh` asks the
  library for GTK; the same library runs the suite on Kirigami with
  `MITSUAMI_BACKEND=kirigami QT_QPA_PLATFORM=offscreen tests/run.sh`.
- The tools are uv's: uv for the project and its lock, ruff to format
  (black's style, 88 columns) and lint (imports ordered as isort's black
  profile orders them, first-party being `src`, `gen/src`, `tests` and
  `examples`: `[tool.ruff]`), ty to type-check. ty has no strict mode, so every rule is an error,
  those off by default too (`[tool.ty.rules]`): silence one only with a
  comment that says why. All are pre-commit hooks (`pre-commit install`),
  run from the lock with `uv run`. The generator formats what it writes
  with ruff.
- The package is a public library: its runtime dependencies take
  compatible ranges (`cffi>=2.0,<3`), and the lock pins the tools.
  libmitsuami is pinned exactly, as it ships inside the wheel.
- macOS and Windows are tested on the user's real machines, by
  mitsuami-mac-agent and mitsuami-windows-agent, with the user's approval of
  each run. Don't start CI runs there unless asked.
- Commits: imperative, plain subjects, one feature at a time, each once its
  tests pass. Tags are signed. Ask before creating a remote or pushing.
- Write in short, plain sentences that say why, as mitsuami's `CLAUDE.md`
  asks. Put findings worth keeping in the docs.
