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

### 2.2 mitsuami

What people write. `examples/counter.py` is the counter on it:

```python
def build() -> mi.Window:
    clicks = 0
    label = mi.Text("Not clicked yet")
    button = mi.Button("Click me")

    @button.clicked.connect
    def count() -> None:
        nonlocal clicks
        clicks += 1
        label.text = f"Clicked {clicks} times"

    return mi.Window(
        "Counter",
        mi.Column(label, button, gap=mi.Spacing.MD, padding=mi.Spacing.LG),
        size=(320, 0),
        sizing=mi.WindowSizing.FIT_CONTENT_HEIGHT,
    )


mi.run("com.example.Counter", "Counter", build)
```

mitsuami-gen writes `_enums.py` and `_nodes.py` (`api_writer.py`); the rest
is hand-written: `_core.py` (what every node stands on), `_app.py` (the
run, the callbacks, posting, timers), `_classes.py`, `_features.py`, `_values.py`,
`_signal.py`, `_errors.py`.

- **A class per kind,** with that kind's properties and events: each
  property's kinds, each event's kinds and what turns it on (`enabledby`)
  are the registry's. What every kind takes is on `Node`, the layout
  included: a property per `MimiLayoutInfo` member, each setting its mask's
  bit with the members that share it. A kind its own call makes (a
  window, a list) gets a private generated base (`_Window`) and a
  hand-written class. Kinds that hold children (`kinds=` on
  `mimiAppendChildren`) take them in their constructor and have `add`,
  `insert`, `clear` and iteration.
- **Constructors take keyword arguments,** every property and `on_<event>`,
  typed by a `TypedDict` per class (`ButtonOptions`), and a kind's text
  (`text=` on the kind) first: `mi.Button("Save", enabled=False)`.
- **Properties read back** what was last set, or what the user changed
  where an event reports it (`reports=` on the event's member): a field's
  text follows typing. Before the first set they read the registry's
  `default` (per kind with `defaults=`), and a set equal to it is skipped;
  where the platform picks the value (`platform`), the getter reads None
  and the first set always goes. Layout members start at their `default`.
- **Events are `Signal`s:** `button.clicked.connect(f)` (also a
  decorator), typed by the event's values (`Signal[[str]]`). One a
  property turns on (a box's `clicked`, `MIMI_BOOL_PROPERTY_CLICKABLE`) sets
  it while it has handlers, and that property isn't exposed. Events a call
  turns on (keys, file drops, menus) and rows are hand-written, later.
- **Enums are `IntEnum`s and `IntFlag`s,** named without the prefix
  (`mi.Spacing.MD`). One that gets a value it doesn't know, from a newer
  library, takes it as `UNKNOWN_<n>` rather than failing (DESIGN.md §15).
- **Names read as Python's:** snake_case from the registry's names. The
  vocabulary in `api_writer.py` renames only where two names would meet
  (`text_color` beside a text's `text`) or a Python name is taken
  (`ListView`); the generator fails if a class would get two members of
  one name.
- **Errors raise.** A refused call raises `MitsuamiError` with the message
  the debug messenger gave for it, its id and its result. Warnings go to
  `mi.messages`, or standard error. Calls before `run` or off the app's
  thread raise RuntimeError saying what to do.
- **The tree owns nodes.** A node lives, its handlers too, until it's
  destroyed: by `destroy()`, with its parent, or with the app. Nodes are
  found by handle in a table that holds them until `NODE_DESTROYED`, so
  `userData` isn't used.
- **A window closes itself** when the user asks, unless `close_requested`
  has a handler, which then decides.
- **Calls beyond properties go where the registry says.** Each call's
  members (`FEATURES` in `api_writer.py`) are put on the classes of the
  kinds its node parameter takes (`kinds=`): children on the eight kinds
  that hold them, `scroll_to` on scroll views, `keys` on what
  `mimiSetKeys` takes, `capture` on windows, `set_menu` on every node.
  What they do is `_features.py`'s, `_menus.py`'s or `_requests.py`'s.
  A kind made by its own call has a hand-written class over the
  generated base (`Window`, `ScrollView`, `DrawnView`, `ListView`,
  `TableView`, `TreeView`), whose members are those calls' (lists' and
  tables' rows, a tree's children).
- **Requests are `Request` objects,** done when their answer comes:
  `add_done_callback`, `then`, `result`, `cancel`. A dialog or alert the
  user dismisses answers None; one the app cancels ends with
  `RequestCancelledError`; one the platform can't do, `RequestError`.
  In a task they're awaited (§5); cancelling the task cancels them.
- **Menus** are `MenuItem`s, `Separator`s and `Submenu`s, each item with an
  action. They go to the library flat, with an id per item counted in
  order; choosing one runs its action. A menu built as it opens
  (`build_menu`) answers `MENU_OPENING` before the callback returns.
- **Rows are items.** `ListView`, `TableView` and `TreeView` take items and
  a function that builds an item's row (a table's cell), which the
  platform calls as it shows it. Each item keeps a row key while it stays,
  by a key function (the item itself by default), so setting the items
  again keeps the rows that stay and gives the newest object; `insert`,
  `append` and `remove` cross alone. A tree asks for an item's children
  when it's first opened.
- **Drawn views** get a `Canvas` and the size to draw at in their draw
  function, which may draw only. An exception there, or in a build
  function, ends the run on the next event, since those callbacks can't
  make the call that ends it.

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

Decided, and built in the Pythonic layer (`_app.py`):

- **Exceptions never cross into C.** A callback catches what its code
  raises, ends the run (`mimiRequestExit`) and the run raises it again when
  `mimiRunInstance` returns. `tests/test_raw_counter.py` does it by hand.
- **An event's strings live only during the callback,** so they're copied.
- **The Pythonic layer's callbacks are cffi's `extern "Python"`**, one per
  `PFN_*` type, declared by the generator (`pymimi_cb_mimiEventCallback`):
  static C functions, not closures, which need no writable and executable
  memory (hardened macOS) and are faster.
- **Several runs in one process** work: an instance after another, as the
  tests do (2026-12-13).
- **Threads:** one instance per process, and every call on its thread but
  those the registry marks `thread="any"`. Other threads reach it through
  `mimiPostEvent`: `mi.post(f)` runs a function there, and `mi.invoke(f)`
  gives its result as a `concurrent.futures.Future`.
- **Timers:** `mi.after(seconds, f)` and `mi.every(seconds, f)`, through
  `mimiCreateTimer`.

**asyncio runs as a guest of the platform's loop** (`_asyncio.py`,
decided 2026-12-13). The platform's loop owns the thread, as it must on
macOS' main thread and in WinUI's run mode (it has no embedded mode), so
asyncio can't run its own loop there. As Trio's guest mode does, a thread
waits for what asyncio waits for (its sockets and pipes, its next timer, a
wake-up byte) and posts to the app's thread when something's ready
(`mimiPostEvent`, which every platform takes in run mode); there asyncio's
own `_run_once` runs the ready callbacks. So coroutines run on the app's
thread and use nodes, `await` works on a `Request`, and `asyncio.sleep`,
sockets and `call_soon_threadsafe` work as in any loop.

- The seam is the loop's selector: the loop's `select` returns what the
  waiter thread found, while registering goes to the real selector the
  thread waits on; one of the two selects at a time. The rest is
  asyncio's own code, reached through internals (`_run_once`, `_ready`,
  `_scheduled`, `_write_to_self`) that Python 3.13 opened for loops like
  this one (`_run_forever_setup`, `_run_forever_cleanup`); on 3.12 the
  loop does those steps itself. The tests run on 3.12, so a change there
  in a later Python shows when the tests run on it.
- After each event the app's code handled, the loop wakes the waiter if
  what the code scheduled is due before the waiter's wait ends.
- `run`'s `ready` may be an async function: it starts eagerly
  (`asyncio.eager_task_factory`), to its first `await`, since an app with
  no window at the end of that turn ends.
- An exception no one handles (a task's, a callback's) ends the app as a
  handler's does. Tasks left when the app ends are cancelled and given
  their turns to end, before the nodes go.
- `asyncio.run` and `run_forever` on this loop raise: `mitsuami.run` runs
  it.
- On Windows it's a selector loop, as asyncio's `SelectorEventLoop` is
  there: sockets work, subprocess pipes don't (asyncio's own limit for
  that loop). Not tried on Windows or macOS yet.

## 6. What the registry doesn't say yet

Nothing known now. Found while writing the Pythonic layer (2026-12-13),
and added to the registry by mitsuami c-api the same day (libmitsuami
`74467be`):

- which property an event's member reports (`reports=`, `8aa413d`), so a
  property follows the user's edits; mitsuamia had a hand-written table;
- what each `MimiLayoutInfo` member starts as (`default=`, `f7d9687`); it
  was only in a comment (shrink "starts at 1").

### Library bugs found

- **A menu bar shortcut pressed through `MIMI_ROP_testing` aborted** on
  GTK: `mimiPressKeyROP` reached GTK's action while the core held its
  `Ui`, and `menu_activate` panicked ("RefCell already borrowed") in a
  callback that can't unwind. Fixed in mitsuami c-api `d969bbb`
  (libmitsuami `dc95417`), the day it was reported. On GTK a synthesized
  key with modifiers goes to a focused control that isn't a text field:
  a text input and the window refuse it.
- **A file dialog cancelled right after it shows can crash GTK,** now
  and then (2 runs in about 28): its portal exports the parent window's
  handle asynchronously, and the callback runs on the freed dialog
  (`window_handle_exported`, `gtkfilechoosernativeportal.c:461`). Reported
  to libmitsuami, with the symbolized trace (2026-12-13), for mitsuami-gtk
  to hold the cancel until the dialog has shown; the test's dialog case is
  skipped meanwhile.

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
   counter. (Done, 2026-12-13, on GTK under Broadway: properties, events,
   layout, scroll views, requests, keys, file drops, menus, drawn views,
   lists, tables and trees, and asyncio as a guest of the platform's loop.
   Left: the tray, a sidebar's sections, translations and the app's other
   events (reopened, language changed, notification activated).)
5. Extensions: extras' and testing's classes, and mitsuami-gen's app mode,
   for an app's own extension from its fragment.
6. The pytest plugin on `MIMI_ROP_testing`, then wheels.
