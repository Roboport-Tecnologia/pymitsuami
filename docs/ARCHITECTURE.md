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
- **Names read as Python's,** not the registry's: snake_case, and on a
  kind's class a member that starts with the kind's own word drops it
  (`Button.role`, `Popover.shown`, `Window.resized`). A kind's own text
  (`text=` on the kind) is `text` where it's a label or a field's value
  (`Button.text`, `TextInput.text`, as `text_changed` reports it); a
  title, an icon's name and a file keep theirs. The vocabulary in
  `api_writer.py` renames only where two names would meet (`text_color`
  beside a text's `text`) or a Python name is taken (`ListView`); the
  generator fails if a class would get two members of one name.
- **Docstrings are the registry's,** its C names in them as Python's:
  `MimiButtonRole` reads `ButtonRole`, `MIMI_BUTTON_ROLE_CANCEL`
  `ButtonRole.CANCEL`, a property's value its attribute, an event's type
  its signal.
- **Errors raise.** A refused call raises `MitsuamiError` with the message
  the debug messenger gave for it, its id and its result. Warnings go to
  `mi.messages`, or standard error. Calls before `run` or off the app's
  thread raise RuntimeError saying what to do.
- **A handler's exception** can't unwind into the platform's loop. With
  nothing on `mi.unhandled_exception`, the first ends the app and `run`
  raises it: right while developing. A released app connects a handler,
  to report it and keep the user's work, and the app goes on; if that
  handler raises, the app ends. SystemExit and KeyboardInterrupt always
  end it.
- **The tree owns nodes.** A node lives, its handlers too, until it's
  destroyed: by `destroy()`, with its parent, or with the app. Nodes are
  found by handle in a table that holds them until `NODE_DESTROYED`, so
  `userData` isn't used.
- **A node hears when it's put in a window** (`window_changed`, with the
  window or None). A node is built before it's put anywhere, while Rust's
  views know their window as they're built. So code that needs the
  window, to add a toolbar item or set the window's menus, waits for it.
  The library sends no event for this: every insert goes through this
  layer, which walks the moved tree only while some node listens.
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
- **Extensions' controls** get a module per extension and a class per
  call that makes them without callbacks, generated as mitsuamia's are
  (`extension_writer.py`): `mitsuami.extras.TextArea`. The create info's
  members are the constructor's parameters, required ones first. Its
  other outputs are attributes, of their kind's class (`kind=`):
  `TextArea.area` is a `mi.TextArea`. What the call makes inside an
  output (`parent=`) or moves there (`reparents=`) is that output's child
  in the tree. A setter on its node (`made=`) is a property, and one that
  mirrors an output's property (`mirrors=`) reads it there, so
  `TextArea.value` follows typing. Without the extension enabled in `run`,
  the constructor raises RuntimeError and says so. Controls made with a
  callback (a platform's native view) are made through mitsuami.raw and
  adopted. Testing's calls make no node, so it has no module.
- **Native tweaks.** `node.set_native_tweak(toolkit, tweak)` runs `tweak`
  on the node's own native object, through the toolkit's native extension
  (`mi.native_extension()` names it, for `run`). Rust's tweaks get the
  toolkit's typed object; Python has no one binding for each toolkit, so
  `tweak` gets the object's address, for PyObjC, PySide6 or ctypes to
  wrap. A tweak for another toolkit does nothing, so an app gives one per
  toolkit. Which extension is which toolkit's is a table in `_native.py`:
  the registry says it in `mimiGetToolkit`'s prose.
- **Requests are `Request` objects,** done when their answer comes:
  `add_done_callback`, `then`, `result`, `cancel`. A dialog or alert the
  user dismisses answers None; one the app cancels ends with
  `RequestCancelledError`; one the platform can't do, `RequestError`.
  Awaiting them waits for how asyncio and the UI loop meet (§5).
- **Menus** are `MenuItem`s, `MenuSeparator`s and `Submenu`s, each item
  with an action. They go to the library flat, with an id per item counted
  in order; choosing one runs its action. A menu built as it opens
  (`build_menu`) answers `MENU_OPENING` before the callback returns.
- **Menus follow state,** as Rust's reactive ones do: an item's title,
  mark (`checked`, `radio`), `enabled` and `visible`, and a submenu's
  title and items, may each be a function (`Live`). After each event the
  app's code handled, every menu with functions in it (menu bars, the
  tray, a node's menus, a sidebar's items') is read again and, if what it
  would send changed, sent again: the C API's "set it again to change it",
  which is what Rust's effect does too. Ids stay while the menu's shape
  does. `refresh_menus()` does it on demand; a built menu reads its
  functions as it opens.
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

Still to decide: how asyncio and the UI loop share the thread. Run mode
gives the thread to the platform; embedded mode with `mimiPumpEvents` lets
a host loop drive it, but WinUI has no embedded mode, so the answer must
work in run mode on Windows.

Tried and reverted (2026-12-13): asyncio as a guest of the platform's
loop, as Trio's guest mode runs. A thread waited on the loop's selector
and posted to the app's thread, where asyncio's `_run_once` ran the ready
callbacks. It worked on GTK, sockets and tasks included, but it rested on
asyncio's private internals (`_run_once`, `_ready`, `_scheduled`,
`_write_to_self`, a selector swapped under the loop). A design on public
API is to be researched. The commit and its revert keep it for reference.

## 6. What the registry doesn't say yet

- **Which kinds take a button menu.** mimiSetMenu takes
  `MIMI_MENU_TARGET_BUTTON_MENU` only for menu buttons and split buttons
  (`menus.rs`), but the registry says so only in prose.
  `BUILDS_BUTTON_MENU`'s `kinds=` leaves out the split button, whose menu
  is set, not built. So a `menu=` keyword can't be generated yet. Proposed
  2026-12-13: `kinds=` on each `MimiMenuTarget` value, checked against
  `menus.rs`. The libmitsuami session has sent it to c-api. Meanwhile
  `set_menu(..., BUTTON_MENU)` after the constructor.

Settled: MIMI_ROP_testing chooses from a menu built as it opens
too (BUILDS_*_MENU): the action sends MENU_OPENING first, the app answers
with mimiSetMenu, and the id is chosen from that menu (mitsuami c-api
ae1af87, libmitsuami `72e085d`, 2026-12-13).

From porting the showcase (§9), added in mitsuami c-api
c631249 (libmitsuami `52948c3`, 2026-12-13):

- mimiSetNumberRange's kinds (a slider and a number input; a progress
  bar's value is a fraction) and its parameters' `default=` (0, 100, 0),
  which `range` reads before it's set. A range clamps the value and
  reports nothing, as any change the app makes: `range` clamps the cached
  `value` too.
- An icon or image without a label is decorative, as in Rust; only a
  button without one warns.
- A zeroed window size is Rust's default: `MimiWindowSizing` renumbered so
  0 fits the content's height (an ABI change before 1.0), and a width of 0
  is 480. `Window()` with no size is that.
- MIMI_ROP_testing 3: SIDEBAR_ITEM_MENU_ITEM_ROP, MENU_ITEM_ROP documented
  (a menu or split button's menu), and a radio group's option chosen by
  SET_VALUE_ROP with its text.

Added for this binding: which toolkit the library is built for
(`mimiGetToolkit`, `mi.toolkit()`), and a menu target of its own for a
sidebar item's menu (`MIMI_MENU_TARGET_SIDEBAR_ITEM`, with the registry's
`target=` on menu arrays), both in mitsuami c-api 96c2bdd (2026-12-13).

Found while writing the Pythonic layer (2026-12-13),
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
- **A file dialog cancelled right after it showed could crash GTK,**
  now and then (2 runs in about 28): its portal exports the parent
  window's handle asynchronously, and the callback ran on the freed
  dialog (`window_handle_exported`, `gtkfilechoosernativeportal.c:461`).
  Fixed in mitsuami c-api `f8d8846` (libmitsuami `b5c2372`): the cancel
  waits for the export. The test's dialog case passes 10 runs in 10 with
  freed memory poisoned (`GLIBC_TUNABLES=glibc.malloc.perturb=165`).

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
   lists, tables, trees, the tray, a sidebar's sections, translations and
   the app's own events. Left: awaiting requests, which waits for a design
   on asyncio's public API (§5), and sidebar items' menus (§6).)
5. Extensions: extras' and testing's classes, and mitsuami-gen's app mode,
   for an app's own extension from its fragment. (Extras' classes done,
   2026-12-13.)
6. The pytest plugin on `MIMI_ROP_testing`, then wheels.

## 9. The showcase

`examples/showcase` is mitsuami's Rust showcase ported page by page (all
but the GPU surface), to refine the API against what the Rust examples do:
`uv run python examples/showcase [page]`. `tests/test_showcase.py` opens
every page in its window and fails on an error, an exception or a library
warning. Pages mark `# GAP` where the API still falls short.

What it changed (2026-12-13): names (`text_style` alike on every kind that
has it), `Grid`, lengths and tracks (auto, max-content, em, rem, fr),
`Color.hex`, `Edges.sides`, `Shortcut.function`, `launch_url` apart from
`launch`, `count_graphemes`, `text_area_insets`, `TreeView.set_loading`,
`node.window`, a group's title as a keyword after its children, the calls'
properties as constructor keywords (`a11y_role`, `tab_index`, `range`,
`keys`…), Rust's default window size, and `destroy()` and `is_destroyed`
right for a node the library already destroyed.

Since: menus follow state (§2.2), so the menu pages set their menus once.
A node hears when it's put in a window (`window_changed`, §2.2), so the
toolbar, menus and shortcuts pages no longer post to read it.

Still open on this side:

- **A button's menu isn't a constructor keyword:** `set_menu(...,
  BUTTON_MENU)` after making it, until the registry says which kinds take
  one (§6).
- **Native tweaks** wait for the platform extensions (step 5).
