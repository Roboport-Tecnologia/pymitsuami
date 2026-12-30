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
§15). The Rust API (2.7, with 3.0 in development) is generics, closures
and lifetimes, with neither. And building the wheel around a libmitsuami
needs no Rust toolchain.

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
  `mimiDestroyInstance` is too: it forgets them, so they return
  `FUNCTION_UNSUPPORTED` again. They were that instance's, and the next
  may not enable them. A plug-in stays loaded for the process (DESIGN.md
  §10), so a pointer kept was stale, not dangling.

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
run, the callbacks, posting, timers), `_classes.py`, `_rows.py`,
`_menus.py`, `_requests.py`, `_drawing.py`, `_surface.py`, `_native.py`,
`_instance.py`, `_features.py`, `_values.py`, `_signal.py`, `_errors.py`,
`testing.py` and `pytest_plugin.py`.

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
- **Properties read the library** (its getters, one per setter family,
  since mitsuami c-api 8e65f13): what was set, what the user changed since
  (a field's text follows typing), or the default, per kind. The binding
  keeps no copy, so nothing drifts and `reports=` isn't needed for them.
  Where the platform picks the value (`default="platform"`), the getter
  reads None until something is set (the getters' `set`). A set equal to
  what the library holds is skipped, as some platforms reset a control's
  state on any set; while the platform picks the value, the first set
  always goes. Layout members read the library too (`mimiGetLayout`, and
  `mimiGetGridTracks` for a grid's tracks); a set sends its member's mask
  bit, with the members that share it as the library holds them. So do
  the members whose setter has a getter (`gets=` in the registry): range,
  keys, role, label, a table's sort. Those without one are the app's own
  values, which the binding keeps (debug name, tab index, a window's least
  size, a sidebar's sections, menus).
- **Events are `Signal`s:** `button.clicked.connect(f)` (also a
  decorator), typed by the event's values (`Signal[[str]]`). One a
  property turns on (a box's `clicked`, `MIMI_BOOL_PROPERTY_CLICKABLE`) sets
  it while it has handlers, and that property isn't exposed. Events a call
  turns on (keys, file drops, menus) and rows' are hand-written.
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
- **The tree owns nodes; the app owns loose ones.** A node in a tree (its
  root a window, or a node the library put somewhere, as a list's row
  container) lives, its handlers too, until it's destroyed: by
  `destroy()`, with its parent, or with the app. A loose node, made and not
  put anywhere yet or detached (`detach()`), lives as long as the app
  references it: dropped, its root is destroyed, and what's in it with it.
  Nothing could put it anywhere again. The finalizer posts the destroying
  to the app's thread (`mimiPostCallback`), as a collection may come
  inside a draw or build callback, and it's left if the node was put
  somewhere meanwhile. Nodes are found by handle, in a table that holds
  those in a tree and a weak one for loose ones, until `NODE_DESTROYED`,
  so `userData` isn't used. A row's (or cell's) container has no parent
  while its row is built: the platform parents it once the build returns.
  It's linked to its view instead, which holds it and gives its nodes
  their window. Tested with the collector run often
  (`tests/test_nodes.py`, and the suite under `gc.set_threshold(50)`).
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
- **Extensions' names drop mitsuami's own tag.** An extension's enums are
  in `mitsuami`, beside the core's, and those of mitsuami's own
  extensions (tag `ROP`, Roboport's) lose it, as the core's have none:
  `MimiFileDragROP` is `mi.FileDrag`, `MIMI_FILE_DRAG_DROP_ROP`
  `FileDrag.DROP`, `MimiMenuBarPlaceROP` `mi.MenuBarPlace`. Another
  author's keep their tag, in an enum's name and in its module's
  (`MIMI_BTV_extras` would be `mitsuami.btv_extras`), so two authors'
  names can't meet. Which extension owns a type is the registry's
  (`<require><type>`), and the generator refuses two enums or kinds of
  one name. The user decided this (2026-12-19), over a `mitsuami.ext`
  package: mitsuamia keeps the tag (`Mitsuamia.FileDragROP`).
- **GPU surfaces name no renderer.** `GpuSurface.acquire()` gives a
  `NativeSurface`: its platform, its handles as addresses
  (`WaylandSurface`, `XlibSurface`, `XcbSurface`, `AppKitSurface`,
  `Win32Surface`) and its size now, for whatever the app renders with
  (wgpu, Vulkan, OpenGL, Skia), from any thread. It's held until
  `release()`, a `with` block's end, or the object going. Each platform's
  handles come from its surface extension: `mi.surface_extensions()`
  names those the library has, for `run`. The package depends on no
  renderer; the showcase's GPU page renders with wgpu-py, from its own
  dependency group (`uv sync --group showcase`), handing it the handles as
  wgpu-py's present info. Broadway has no GPU surface:
  `tests/run-wayland.sh` runs the tests on a private headless sway.
- **Testing as the user does.** `mitsuami.testing` drives an app through
  `MIMI_ROP_testing`, as mitsuamia's `Mitsuamia.Testing` does, its members
  functions where C#'s are extension methods. It finds nodes as a screen
  reader's search does (`by_role(window, A11yRole.BUTTON, "Save")`,
  `by_text`, `by_label`, `by_test_id`, `one`), acts on them through the
  platform's accessibility and input (`activate`, `enter`, `select_row`,
  `choose_menu_item(button, "Rename")`, `press_key`, `type_text`, `click`,
  `move_rows`), and reads back what a screen reader would
  (`accessible_state`, `accessible_name`). Menu items are chosen by title:
  the id is found by walking the menu's entries as `flatten` numbers them,
  a built menu built to find it; the menu bar's and tray's entries are
  kept for it. `windows()` and `windows_titled()` give the app's windows.
  With `run(created=lambda _: use_scripted_services())`, the platform's
  services are testing's: a request waits for the test (`take_request`)
  and is answered as the user or the platform would (`choose("Delete")`,
  `open(paths)`, `save(path)`, `answer(outcome)`); the clipboard,
  notifications, the menu bar and the tray are faked. It's a submodule,
  not imported by `mitsuami`: an app sees it only where it asks.
- **The toolkit an app runs on** is `mi.toolkit()`: the library's own,
  or for one built with two (`gtk-kde`, `win32-fallback`) the one chosen
  as the app starts. `run(toolkits=...)` names those it may run on
  (`ToolkitFlags`, none: any), and starting fails if none can. A process
  runs one toolkit: an app can't start on the other later, so the test
  of the other runs its app in a new process.
- **Native tweaks.** `node.set_native_tweak(toolkit, tweak)` runs `tweak`
  on the node's own native object, through the toolkit's native extension
  (`mi.native_extensions()` names those the library has, for `run`: two
  for a library with both of a platform's toolkits, `gtk-kde` or
  `win32-fallback`, whose running one is used; a Win32 control's is its
  `HWND`). Rust's tweaks get the
  toolkit's typed object; Python has no one binding for each toolkit, so
  `tweak` gets the object's address, for PyObjC, PySide6 or ctypes to
  wrap. A tweak for another toolkit does nothing, so an app gives one per
  toolkit. Which extension is which toolkit's is a table in `_native.py`:
  the registry says it in `mimiGetToolkit`'s prose.
- **Requests are `Request` objects,** done when their answer comes:
  `add_done_callback`, `then`, `result`, `cancel`. A dialog or alert the
  user dismisses answers None; one the app cancels ends with
  `RequestCancelledError`; one the platform can't do, `RequestError`.
  Awaiting them is designed, not built (§5.1).
- **Menus** are `MenuItem`s, `MenuSeparator`s and `Submenu`s, each item
  with an action. They go to the library flat, with an id per item counted
  in order; choosing one runs its action. A menu built as it opens
  (`build_menu`) answers `MENU_OPENING` before the callback returns.
  Each menu `mimiSetMenu` sets is a property and a keyword on the kinds
  its target's `kinds=` names: `context_menu` on every node, `menu` on a
  menu button and a split button.
- **Menus follow state,** as Rust's reactive ones do: an item's title, mark
  (`checked`, `radio`), `enabled` and `visible`, and a submenu's title and
  items, may each be a function (`Live`). Once the turn is over after each
  event the app's code handled, or that changed a value whether heard or not
  (`reports=`, and rows' events), every menu with functions in it (menu
  bars, the tray, a node's menus, a sidebar's items') is read again and, if
  what it would send changed, sent again: the C API's "set it again to
  change it", which is what Rust's effect does too. Ids stay while the
  menu's shape does. `refresh_menus()` does it on demand; a built menu reads
  its functions as it opens. After the turn, as a page a handler destroys is
  gone before its `destroyed` comes, where the app lets go of it. What
  changes with an unheard event that reports no value (the focus, a scroll,
  a window's size) needs a handler, or `refresh_menus()`.
- **Rows are items.** `ListView`, `TableView` and `TreeView` take items and
  a function that builds an item's row (a table's cell), which the
  platform calls as it shows it. Each item keeps a row key while it stays,
  by a key function (the item itself by default), so setting the items
  again keeps the rows that stay and gives the newest object; `insert`,
  `append` and `remove` cross alone. A tree asks for an item's children
  when it's first opened.
- **Numbers and dates** outside a message are written by
  `format_number` and `format_datetime`, as a message's `NUMBER()` and
  `DATETIME()` write them. A `NUMBER()` option left out (None) is the
  style's own, and each one given sets its mask bit. A `currency` makes
  the style a currency's. A naive datetime is local time, as
  `datetime.timestamp` reads it. `translate` takes None for an argument
  with no value.
- **An extension's own translations** (`mimiSetExtensionLocales`,
  `mimiTranslateExtension`) are a plug-in's, and plug-ins are written on
  mitsuami.raw for now. `language_changed` also comes when they're
  replaced: the library gives the app that event too, with nothing to
  tell the two apart.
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
   others it found. A file that is there and can't load (a wheel's, where
   the system has no GTK) is an error saying what it lacks.
4. Never from the working directory. Windows' `LoadLibraryEx` as ctypes
   calls it (beside the executable and the system's folders, not PATH)
   doesn't look there. macOS' `dlopen` does for a bare name, so there the
   loader walks `DYLD_LIBRARY_PATH`, then `DYLD_FALLBACK_LIBRARY_PATH` or
   its defaults (with Homebrew's `/opt/homebrew/lib`), and loads by full
   path. Linux's `dlopen` does only for an empty or relative entry of
   `LD_LIBRARY_PATH`, as the process started with it
   (`/proc/self/environ`: ld.so read it then); a trailing colon is one.
   Without one, a bare name is the system's search. With one, the loader
   walks the absolute entries, then ld.so's cache (`ldconfig -p`), then
   its default folders, by full path. The library's own dependencies
   (GTK, Qt) are still found by that search: only the process's
   environment can fix it.

Extensions other than the platform's are plug-ins since libmitsuami
`cf43640` (2026-12-14): extras is `libmitsuami_extras`, which the library
loads from `mitsuami/extensions` beside itself, or from the folders of
`MIMI_EXTENSION_PATH`. A build leaves it beside the library, so
`tests/run.sh` sets `MIMI_EXTENSION_PATH` to the library's folder when a
build's plug-in is there.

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
  `mimiPostCallback`: `mi.post(f)` runs a function there, and
  `mi.invoke(f)` gives its result as a `concurrent.futures.Future`.
- **Timers:** `mi.after(seconds, f)` and `mi.every(seconds, f)`, through
  `mimiCreateTimer`.
- **Listeners, not the app's callback,** take what the binding asked for
  itself, as a plug-in's would (DESIGN.md §10): a timer's firing
  (`mimiSetTimerListener`), a request's one answer
  (`mimiSetRequestListener`, set as it's made), a posted function. Each
  carries its own `userData`, a cffi handle the binding keeps until the
  one answer, or the timer's end. The instance's callback is left to node
  events and the app's own. A request still open as the app ends gets
  its one answer there too (`tests/test_requests.py`).
- **A composite control listens to its own parts.** A class that owns
  child nodes the app didn't make, and handles their events, follows them
  with a node listener (`mimiAddNodeListener`), as a plug-in's control
  does: it hears them before the app's callback, keeps its state as the
  listener's data, and lets it go at `NODE_DESTROYED`, the last it hears.
  Everything the app makes and handles goes through the instance's
  callback. None of today's classes needs one yet: a scroll view's content
  and extras' parts send their events as any node does (mitsuami-agent,
  2026-12-14).
- **Extensions:** `mi.extensions()` lists those the library has, plug-ins
  included, and `mi.load_extension(path)` loads a plug-in the app ships
  where the library doesn't look.

### 5.1 asyncio

Designed 2026-12-13, not built. A spike ran it on GTK under Broadway, on
Python 3.12 and 3.14 with DeprecationWarning as an error: tasks,
`asyncio.sleep`, `asyncio.timeout`, a TCP server and client,
`asyncio.to_thread`, a subprocess, and tasks cancelled at exit.

**What the app writes.** One loop, on the app's thread, for as long as
`run` runs. Coroutines use nodes with no hop, as handlers do.

    async def save(window: mi.Window) -> None:
        path = await mi.save_file(window)        # a Request is awaitable
        if path is None:
            return
        async with asyncio.timeout(10):
            await upload(path)                   # aiohttp, httpx, anything
        window.title = "Saved"

    @button.clicked.connect
    async def clicked() -> None:                 # a handler may be async
        await save(window)

    mi.run("org.example.app", "App", ready)      # ready may be async too

- A handler that returns a coroutine gets it run as a task. So `async
  def` works, and so do a lambda or a partial over one. A signal whose
  handler answers the platform before it returns (`close_requested`) takes
  no coroutine and raises TypeError, since the answer can't wait.
- `mi.spawn(coro)` starts a task from the app's thread and returns a
  `Spawned`, the binding's own handle, with `cancel()` and `done()`.
  Awaiting it gives the coroutine's result, or raises what it raised. It
  isn't an `asyncio.Task`, so a Trio backend (below) can give the same
  thing. Code that wants the task itself calls `asyncio.create_task`. It
  keeps the task until it's done, which `asyncio.create_task` doesn't, and
  its exception goes where a handler's goes. Async handlers and an async
  `ready` go through it.
- Inside any handler, sync or async, the loop is the running loop.
  `asyncio.get_running_loop()`, `asyncio.create_task` and `loop.call_later`
  work there as they do in any asyncio program. The draw function, the row
  builders and `build_menu` are the exception: they stay outside the loop,
  as they may only draw or build.
- `await request` gives what `result()` gives. Cancelling the task that
  awaits cancels the request, so a timeout takes an alert down.
- `await signal.wait()` gives the next event's values.
- `node.spawn(coro)` is `mi.spawn` for a task that dies with the node. It
  is cancelled on `NODE_DESTROYED`, which stops the common mistake of a
  task setting a label after its window closed. A handler's task is not
  tied to its node, since a save shouldn't be cut off by closing the window.
- `mi.event_loop()` gives the loop to other threads, for
  `asyncio.run_coroutine_threadsafe`. `mi.post` and `mi.invoke` stay.
- An exception from a spawned task, or one the loop reports to its
  exception handler, goes to `mi.unhandled_exception`, or ends the app as
  a handler's does (§2.2). SystemExit and KeyboardInterrupt end it.
- When `mimiRunInstance` returns, tasks still running are cancelled and
  run to their end before the instance is destroyed, then the loop shuts
  its async generators and its executor and closes, as `asyncio.run` does.
  A task that swallows its cancellation hangs the exit there too.

**How it runs.** The platform's loop owns the thread, so asyncio is its
guest, as in the reverted attempt, but through four public things: a
selector passed to `asyncio.SelectorEventLoop(selector)`, a
`selectors.BaseSelector` subclass, `loop.run_forever()` and `loop.stop()`.
The loop is the stock one, not a subclass.

- A turn is one `run_forever()` call that returns at once. The loop calls
  our selector's `select(timeout)`. That method records the timeout, hands
  over the I/O events a watcher thread found, and calls `loop.stop()`. The
  loop then runs what's ready and returns, which is what `stop()` is
  documented to do when called while running.
- The timeout the loop passes to `select` is how long it could sleep: 0
  when callbacks are ready, the time to its next timer, or None. That's
  how the binding learns it without reading `_ready` or `_scheduled`. The
  argument is the selector interface's, but its value is asyncio's
  behaviour, not a documented promise. A selector loop that passed a longer
  one would miss its own timers, and a shorter one only wakes us early.
- Every platform event is a turn, and the event's handlers run inside
  `select`, before the loop's own callbacks. That's why the loop is the
  running loop in a handler. Turns repeat until one has nothing to do
  (no handlers, no I/O, a nonzero timeout): its timeout is the one to
  wait. Past a 4 ms budget the turn posts itself and returns, so the
  platform's events get in between.
- The watcher thread owns the real selector (`selectors.DefaultSelector`).
  It waits on the registered files, until the deadline of the last turn,
  and on a socket pair of its own. When a file is ready or the deadline
  passes it posts a turn with `mimiPostEvent` and stops until that turn
  ends, so a file that stays ready doesn't spin. `call_soon_threadsafe`
  from any thread writes the loop's own wake-up socket, which the watcher
  sees like any file.
- The app's thread never touches the real selector. Our selector keeps the
  map asyncio reads, and queues registrations for the watcher. A turn
  wakes the watcher only when registrations changed or the deadline got
  sooner. A turn that changes neither costs no system call.
- At exit the watcher stops and our selector waits on the real one itself,
  so `run_until_complete` can finish the cancelled tasks.

Measured in the spike: an event whose handler does nothing with asyncio
costs two iterations, 2.4 µs on 3.12 and 3.2 µs on 3.14. An app idle for
0.3 s ran no turns of its own.

**Limits.**

- Windows gets the selector loop, without subprocesses or pipes (see
  Windows, below). Not yet run on Windows or macOS.
- `asyncio.run` and `loop.run_until_complete` inside the app raise, as
  the loop is already running. uvloop can't be the loop: it takes no
  selector.
- With 50 tasks that never wait, a 5 ms platform timer fired 9 times in
  0.2 s instead of 40. The UI stays live but slows. The budget and where
  the re-post lands among the platform's sources need tuning per platform.
- A nested platform loop (a tracked menu, a live resize on macOS) delivers
  events while a turn may be on the stack. Those handlers run at once,
  inside the outer turn, and the turn they'd have started is skipped.

**Windows.** The guest needs only `mimiPostEvent`, so WinUI's run mode is
enough. The loop there is `asyncio.SelectorEventLoop`, which Windows
doesn't make by default, with `select()` under it.

- Sockets work: TCP, UDP, TLS, so aiohttp, httpx, websockets and database
  drivers. `select()` takes 512 sockets at most there. The spike passes
  with `selectors.SelectSelector` as the real selector, on Linux.
- `asyncio.create_subprocess_exec`, `create_subprocess_shell` and
  `connect_read_pipe` raise NotImplementedError: they're the proactor
  loop's. For a command run to its end, `await asyncio.to_thread(
  subprocess.run, ...)`. For one whose output is read as it comes, the
  Trio backend, which uses IOCP.
- Not the proactor loop as the guest. It takes a proactor where the other
  takes a selector, and calls its `select(timeout)` the same way, but
  `asyncio.IocpProactor` isn't documented, and a completion port can't be
  watched from a second thread without taking its completions.
- Not built until an app needs it: a subclass that overrides the public
  `subprocess_exec` and `subprocess_shell` to run the process on a
  proactor loop in a thread of its own, with a transport that carries its
  pipes across. It's on public API, but it's a few hundred lines to keep.
- To try on a real machine, as nothing here ran there: that a post from
  the watcher's thread arrives while the user drags or resizes a window
  or holds a menu open (Win32 runs its own loop then), so tasks don't
  stall; the socket pair, which Windows makes over loopback TCP, as
  asyncio's own wake-up is; and the turn budget.

**No dependency.** It needs only the standard library. anyio and what's
built on it (httpx) run on this loop as on any asyncio loop. Considered
and left:

- A hand-written `AbstractEventLoop` on `mimiPostEvent` and timers. It
  would have no transports, so no `create_connection`, so no aiohttp.
- qasync's and PyGObject's way, subclassing the selector loop and turning
  the toolkit from `select`. It needs a platform loop that can be pumped,
  and WinUI has none (run mode only).
- Trio's guest mode as the only backend, with anyio on top. Libraries
  written to asyncio itself wouldn't run.
- asyncio on a second thread. Every touch of a node would be a hop.
- asyncio as the host, pumping with `mimiPumpEvents`. Not on WinUI, and a
  platform's nested loop stalls asyncio.

**Trio, planned as a second backend.** Not spiked. One backend per run,
chosen in `run` (`backend="trio"`, the extra `mitsuami[trio]`), since an
`async def` handler doesn't say whose it is. asyncio is the default.

- `trio.lowlevel.start_guest_run` needs a thread-safe "run this soon"
  from its host, and `mi.post` is that. Trio waits for I/O on its own
  thread, so the selector and the watcher above aren't used.
- `mi.spawn` and `node.spawn` start the coroutine in a nursery the
  binding owns, and `Spawned.cancel()` cancels its scope.
- `await request` and `signal.wait()` wait with
  `trio.lowlevel.wait_task_rescheduled`, whose abort function cancels the
  request.
- A sync handler isn't inside Trio, so `mi.spawn` is the only way in.
- After `mimiRunInstance` returns, the binding cancels the nursery and
  runs Trio's callbacks from a queue until Trio says it's done.
- On Windows Trio uses IOCP, so subprocesses and pipes work there, which
  the asyncio guest can't give. Libraries written to asyncio don't run.

anyio on asyncio needs nothing: the loop and its tasks are asyncio's own.
A test is to prove it.

Tried and reverted (2026-12-13, commits 9c8b89a and 0505ac9): the same
guest arrangement resting on asyncio's internals (`_run_once`, `_ready`,
`_scheduled`, `_write_to_self`). It worked on GTK. This design replaces
each of those with the selector's `select(timeout)` and `stop()`.

To build, each with its tests: the guest loop, `mi.spawn` and `Spawned`; async
handlers and `ready`; `Request.__await__`; `Signal.wait` and `node.spawn`;
then async tests in the pytest plugin, an anyio test, and the Trio
backend after its own spike.

## 6. What the registry doesn't say yet

Nothing, now. This section keeps what was missing and how it was settled,
what is still open or limited in the libraries, and the bugs found.

Sent to mitsuami-agent from the review of 2026-12-19, with its answers:

- **`mimiGetEnumProperty` costs 7 to 9 us,** 25 times the other getters:
  it tries all 64 values of the property's enum on each call. Every enum
  set pays it too, as a set reads first. A per-property table or an
  early stop would fix it; the binding can only skip the read.
  Fixed in mitsuami c-api `b5fc1877` (`941e9d67`: a table made once per
  property), taken with libmitsuami `f2bbaab`.
- **Removing rows or children is O(n) a call, with no batch.**
  `mimiRemoveRows` of one row, or `mimiInsertRows` at the front, costs
  about 20 ns per row there (1.3 ms at 64,000). Destroying a column's
  children one by one is superlinear (16,000: 161 ms; 64,000: 1.2 s), so
  `clear()` is 80% the library's. A call that destroys or detaches all
  of a node's children, or a cheaper removal, would fix it. Fixed in
  mitsuami c-api `0be1198` (libmitsuami `886a0a4`): the core's destroy no
  longer rewrites a parent's other children, and `mimiSetChildren` gives
  a node its whole list at once. `clear()` empties a node with it, then
  destroys what it held: 64,000 children in a window, on GTK, in 171 ms,
  639 ms with a destroy per child. `set_children()` is that call. Rows
  removed or inserted at a list's front still cost the list's length in
  the library: none of this binding's uses shows it yet.
- **A row's container has no parent while its row is built.**
  `mimiGetParent` gives NULL in the build callback, as the platform
  parents it once the callback returns. The binding now holds the
  container as the library's when it's adopted. By design, on every
  backend: the header says so since mitsuami c-api `b5fc1877`
  (`9f45eb02`). No change in behaviour.

A reopen's arguments are text, not paths: the registry marked them
`path="true"`, as files are (mitsuami c-api `c7ee825`), and a `Path`
normalises what it's given (`""` to `.`, `a//b` to `a/b`). They're
`encoding="platform"` since c-api `90a7580` (libmitsuami `815b042`,
2026-12-20), a general fact: text in the platform's own encoding that
isn't a path, which the generator reads as a `str`, decoded as Python
decodes `sys.argv` (`read_platform`). Written, it isn't bound yet: the
generator refuses it until a property or an input has it.

Qt's number formatter left `minimumIntegerDigits`
out (`3` where the others write `003`): fixed in mitsuami c-api `838d075`
(libmitsuami `0fb2cfb`, 2026-12-15), which pads it as the other backends
do and tests it on each.

Also settled from running the tests on Qt (a `kde` build of
libmitsuami, `QT_QPA_PLATFORM=offscreen`: 93 pass, 2 skip by design), in
mitsuami c-api 81ae7bf (libmitsuami `73ce18f`, 2026-12-14):

- `mimiPressKeyROP` delivers as the keyboard does on both backends: to the
  node's focus, shortcuts first, then the focused control. It took keys
  only at a text field without modifiers on Qt.
- A folded sidebar's items' menus are chosen as a shown one's.
- Kirigami's sidebar has no context menu of its own, as KDE's have none:
  `CONTEXT_MENU_ITEM_ROP` is unsupported there, and that test skips on Qt.
- Typing goes at the caret, which the platform places: the end of a text
  set on GTK, its start on Qt. The extras test types into an empty area.

Settled: which kinds take each menu (`kinds=` on each
`MimiMenuTarget` value), so a menu button's and a split button's `menu=`
is generated (mitsuami c-api 361cee1, libmitsuami `9e8fb42`, 2026-12-13).
MIMI_ROP_testing chooses from a menu built as it opens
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

Which menu each `BUILDS_*_MENU` property builds (`target=`, mitsuami c-api
`e43051a0`, libmitsuami `89e94e4`, 2026-12-26), so `build_menu`'s table is
generated.

Known limit: **on Kirigami 6.13 (Debian 13) the keyboard reaches a folded
sidebar** in a window that opens narrow. Kirigami disables a page it folds
away, but 6.13 does so only as a window is narrowed, so the sidebar takes
keys out of sight. mitsuami records it and doesn't work round it
(2026-12-26). `test_a_key_at_a_sidebar_folded_away_is_refused_as_not_shown`
fails there: the C API doesn't say Kirigami's version, to skip it by.

Open: **on Kirigami 6.13 a control may be "disabled" for a moment as its
window opens** (CALL_ORDER_INVALID to a test's action), now and then on a
busy machine: ten tests in one run, one in two others, none in the rest,
with libmitsuami `355f029` as with `bbdf479` (reported 2026-12-28). Not
seen on newer versions.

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

- **`Tabs` aborted on Kirigami before 6.24** (Debian 13, Ubuntu 25.10),
  whose tab bar has no `delegate`, and **a drawn view didn't hear
  `mimiClickAtROP`'s release** on Qt 6.10.2 and before; a user's clicks
  were heard. Found by running the wheel's tests in containers. Fixed in
  mitsuami c-api `c80672d5` (libmitsuami `25fd1ac`). Kirigami's minimum is
  6.13, Debian 13's, since `083b3724` (libmitsuami `2a58081`), which fixed
  its monospace text and a window that lost its content there.

- **Ours: a layout's lengths were read from freed memory** (`gap`,
  `padding`, `width`, a grid's placement). A struct's member that is a
  struct is cffi's view of it, which doesn't keep it: hold the struct while
  it's read. macOS showed it; Linux's freed bytes stay until they're used
  again, and neither `perturb` nor `PYTHONMALLOC=debug` overwrites them.

- **WinUI refused a test's input for some steps after a window opened**, as
  XAML hadn't loaded the controls yet. Fixed in mitsuami c-api `86a0cc66`
  (libmitsuami `abc9079`).
- **Testing's keys didn't reach the menu bar's shortcuts** on WinUI and
  AppKit. The fix changes only testing's presses: mitsuami c-api `e0532914`
  and `dd18b58c` (libmitsuami `355f029`).

- **An embedded instance ran on GTK where Kirigami was chosen,** in a
  `gtk-kde` library, while `mimiGetToolkit` said Kirigami. Found by
  libmitsuami's own tests; ours passed on the wrong toolkit, and now give
  GTK no display to start on. Fixed in mitsuami c-api `ace7f796`
  (libmitsuami `48174d4`).

- **On Kirigami a file whose name isn't UTF-8 couldn't be trashed or
  opened,** and a dialog's or a drop's path had U+FFFD in it. Fixed in
  mitsuami c-api `1b73085a` (libmitsuami `565ec48`). The trash was checked by
  hand on both libraries. A drop made by testing goes the way a real one
  does since libmitsuami `a8bb825`, so `test_input.py`'s covers it.

## 7. Distribution

- **Name:** `mitsuami` on PyPI, free when checked (2026-12-28). Nothing is
  published: the user decides when.
- **Python 3.12 and later.** The limited-API wheel built for 3.12 serves
  every later one, and the typed layer uses 3.12's `type` statements and
  generics. Development runs on 3.12 (`.python-version`) so the minimum is
  what's tested.
- **Wheels,** one per platform, with libmitsuami in `mitsuami/_lib/`.
  libmitsuami is pinned exactly: it's a binary inside the wheel. Its
  plug-ins go with it, in `mitsuami/_lib/mitsuami/extensions/`, where it
  looks for them. `scripts/build_wheel.py <libmitsuami's build or lib
  folder>` makes one: `setup.py` copies the library in (`MITSUAMI_BUNDLE`),
  then the platform's tool checks what it links and tags the wheel.
  - **Linux:** auditwheel, with GTK 4, libadwaita and what comes with them
    excluded: they're the system's, as a second GTK in the wheel would lack
    the desktop's theme, settings and input methods. Anything else that
    isn't the system's fails the build. The tag is `manylinux_2_34`, the
    glibc the library needs. A system without GTK can install the wheel,
    and importing it says what's missing.
  - **The Kirigami shim** inside the library is C++ on Qt, and Qt refuses
    one built against a newer Qt than the system's (its `qt_version_tag`):
    the app then runs on GTK. So a release's library is built against an
    old Qt, not on a rolling distribution: libmitsuami's
    `packaging/release-linux.sh` does, on Debian 13 (Qt 6.8, glibc 2.34),
    and leaves an install to make the wheel from. That wheel's tests pass
    on GTK and Kirigami on Arch and Fedora 42 and 43 (Qt 6.10), and on GTK
    on Fedora 45 and Debian 13, whose Kirigami fails one (§6). One built on
    Arch (Qt 6.12) can't run on Kirigami on Fedora.
  - **Licences:** `mitsuami/_lib/licenses/` has libmitsuami's two and the
    notices of the Rust crates in it, which ask for them: without them no
    wheel is built.
  - **Windows:** no tool: the wheel is 3.4 MB, `win_amd64`. The DLL needs
    the system's and `VCRUNTIME140.dll`, which Python brings; WinUI is the
    Windows App Runtime's, installed on the system. Its tests pass on
    Windows 11 with libmitsuami `bbdf479` (2026-12-28): it finds its library
    and runs apps on WinUI. Not tried without the runtime or the Visual C++
    redistributable.
    An unpackaged app, as Python's are, runs on WinUI from Windows 11 24H2
    only; before it, starting is refused with a message (libmitsuami
    `e4f9c90`). The wheel has the WinUI library alone, not `win32-fallback`
    (decided 2026-12-27): nothing tells whether an app uses what only WinUI
    has, so a wheel that fell back to Win32 would run some apps broken.
  - **macOS:** delocate; only the system's frameworks are linked. Its tests
    pass on macOS 26.7 on an M1 (2026-12-28, `macosx_11_0_arm64`). uv may pick
    an Intel Python there, and the module then differs from the library:
    the script checks, as delocate doesn't (`UV_PYTHON` chooses).
    AppKit gives macOS 26's controls to a program linked against its SDK,
    and the program is Python, not the library: uv's 3.12.11 has SDK 14.2, so
    the tests on it have the older controls, and Homebrew's 3.14 has 26.5
    (mitsuami-mac-agent, 2026-12-28). The tests pass on both. A packaged
    app can mark its own copy of the interpreter (`vtool`, then sign it
    again), as mitsuamia does its apps' programs.
  - **The source package** has what the module is compiled from
    (`MANIFEST.in`: `ffi/`, `include/`) and no library: it's for a system
    with no wheel, or a distribution's package, and uses the system's
    libmitsuami. Installed so on Debian 13, it passes as the wheel does.
  - `tests/run-wheel.sh <wheel>` runs the tests on an installed wheel, with
    its own library, or on a source package, with the system's. They have
    run on Python 3.12 to 3.15, one wheel for all.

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
   the app's own events, and sidebar items' menus. Left: asyncio and
   awaiting requests, designed in §5.1.)
5. Extensions: extras' and testing's classes, and mitsuami-gen's app mode,
   for an app's own extension from its fragment. (Extras' classes and
   native tweaks done, 2026-12-13, the showcase's included. Left: the app
   mode, whose design is open: mitsuami-gen serves this repository alone.
   An extension's names are in `mitsuami`, mitsuami's own tag dropped, §2.2,
   2026-12-19.)
6. The pytest plugin on `MIMI_ROP_testing`, then wheels. The plugin
   (done, 2026-12-20): `mitsuami.pytest_plugin`, loaded by pytest where
   the package is installed (its `pytest11` entry point). Its
   `mitsuami_app` fixture runs an app through a test's steps
   (`testing.run_steps`: the first yield once the app is ready, the next
   at each tick), with testing's scripted services if asked, and checks
   no app is left running; `--mitsuami-collect-often` runs the collector
   every 50 allocations. Steps wait with `testing.until` and
   `testing.next_request`. Every test runs on them (the tests'
   own helpers, `tests/ui.py`, are gone), but those of ids the library
   numbers, which choose by id with a raw call. Wheels: built and tested
   on Linux, macOS and Windows, and the source package on Linux (§7,
   2026-12-28).

## 9. The showcase

`examples/showcase` is mitsuami's Rust showcase ported page by page, to
refine the API against what the Rust examples do: `uv run python
examples/showcase [title]`, as `"Text area"`. `tests/test_showcase.py` opens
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

Native tweaks are ported (`common.py`'s helpers): GTK's through ctypes,
checked on Broadway; AppKit's through PyObjC and Qt's through PySide6,
which only run where those are installed (PySide6 built against the
system's Qt). No Python binding wraps a WinUI element from its pointer, so
Windows' arms say so in their caption.

Qt's were checked on 2026-12-14 with the system's PySide6 (Arch's, for
its Python 3.14, in a venv that sees system packages: a PyPI wheel brings
its own Qt). Every page opened offscreen. Each `setProperty` was checked to
return True, since a name the item doesn't declare gives a dynamic
property: no error, and no effect. Two findings:
- PySide6 can't convert a `QQuickPalette*`, so `property("palette")`
  raises. The progress page writes `palette.highlight` through
  `QQmlProperty` instead.
- QQC2's GroupBox has no `flat`, so the group page's tweak did nothing,
  as Rust's did (its `set_bool` ignores the failed write). Upstream fixed
  the example in c-api `83f4269`: it hides the GroupBox's `background`,
  and the page now does the same. The setters still make a dynamic
  property for an undeclared name, as their doc says: the maintainer
  declined a warning.

The test suite can't check them: its venv is uv's Python, which can't
load the system's PySide6.

The user ran it by hand on macOS and Windows (2026-12-28), without
wgpu-py on Windows, so not its GPU surface page there.
