# pymitsuami

Python bindings for mitsuami, on libmitsuami's C API (`mimi*`). The
repositories it works with:

- `../mitsuami`, branch `c-api`: the core and the C API (mitsuami-ffi),
  designed in `crates/mitsuami-ffi/DESIGN.md`, with its registry.
- `../mitsuami-extras`, branch `c-header`: extra widgets, the extension
  `MIMI_ROP_extras`.
- `../libmitsuami`: the C API as one shared library, with its C and C++
  wrappers, generated from the registry as this project's layers are.
- `../mitsuamia`: the C# bindings. This project mirrors its layers and
  rules (its `docs/ARCHITECTURE.md`).

`docs/ARCHITECTURE.md` has the design, what's decided and why, and what
the registry doesn't say yet.

Other sessions own those repositories: work only in this one. A fact the
binding needs that the registry lacks, or a gap in the C API, goes to the
session working in `../libmitsuami` (ListAgents finds it) with the case and
a proposal. Don't guess and don't patch around it. List it in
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
- `src/mitsuami/`: the Pythonic layer.
- `examples/`: the counter, on each layer. The tests run them.

## Rules

- Generated files (`ffi/cdef.h`, `ffi/source.c`, `src/mitsuami/raw/_api.*`)
  are never edited by hand: change the generator. What a generated wrapper
  may do comes from registry facts (`kinds=`, `made=`, `kind=`,
  `answer=`, `bitvalues=`, `path=`, `default`, `parent=`, `reparents=`,
  `mirrors=`, `<helpers>`, the return type), never from names.
- After changing the generator or the registry, run `uv run --package
  mitsuami-gen mitsuami-gen`, then `uv sync --reinstall-package mitsuami`,
  which compiles the module again.
- Run `tests/run.sh` with `MITSUAMI_LIBRARY` set (a libmitsuami build:
  `cargo build --release` in `../libmitsuami`, without changing it). It
  checks the generated files are fresh, formats, lints, type-checks, and
  runs pytest on a private Broadway display (`gtk4-broadwayd`).
- ruff formats and lints, mypy checks in strict mode: both are pre-commit
  hooks (`pre-commit install`), run from the lock with `uv run`. The
  generator formats what it writes with ruff.
- uv manages the project and its lock. The package is a public library:
  its runtime dependencies take compatible ranges (`cffi>=2.0,<3`), and the
  lock pins the tools. libmitsuami is pinned exactly, as it ships inside
  the wheel.
- macOS and Windows are tested by the user on real machines: don't start
  CI runs there unless asked.
- Commits: imperative, plain subjects, one feature at a time, each once its
  tests pass. Tags are signed. Ask before creating a remote or pushing.
- Write in short, plain sentences that say why, as mitsuami's `CLAUDE.md`
  asks. Put findings worth keeping in the docs.
