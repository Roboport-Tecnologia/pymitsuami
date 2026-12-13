"""Menus: mitsuami's examples/menus.rs.

2ksbox's launcher with a menu bar: the app's menus (File, Help), and each
window's own (the Launcher's Machine and View, the Editor's Format). Where
they show is the platform's: macOS's menu bar, GNOME's primary menu, a menu
bar in each window on Windows, and KDE's hamburger menu.

- Machine > Start becomes Pause while it runs, and Reset appears.
- View > Show Sidebar and the zoom choices show check marks.
- File > Open Recent grows as machines are started.
- Settings… and About go where the platform puts them (the app menu on
  macOS, the end of the menu on GNOME and KDE); on macOS, Quit is the
  app's own, which asks first.
- File > Edit Notes… opens the Editor, which shows the app's menus and its
  own Format menu; on macOS, Format is in the menu bar while the Editor is
  the main window.
- Settings… opens a dialog: on Windows, GNOME and KDE it has no menus, as
  dialogs there don't; on macOS the menu bar stays the app's.

The app's menus are the page's while it's shown: it clears them as it goes.
Where Windows puts the bar (in the title bar, or a button there) is chosen
before the app runs, in the Rust example's `main`, so not here.
"""

from __future__ import annotations

from collections.abc import Callable

import mitsuami as mi

PRIMARY = mi.ShortcutModifierFlags.PRIMARY


def window_of(node: mi.Node) -> mi.Window | None:
    """The window a node is in, if it's in one."""
    window = node.window
    return window if isinstance(window, mi.Window) else None


def checked(on: bool, radio: bool = False) -> mi.MenuCheck:
    if radio:
        return mi.MenuCheck.RADIO_ON if on else mi.MenuCheck.RADIO_OFF
    return mi.MenuCheck.CHECKBOX_ON if on else mi.MenuCheck.CHECKBOX_OFF


def launcher() -> mi.Node:
    running = False
    sidebar = True
    large = False
    recent: list[str] = []
    editor: mi.Window | None = None
    settings: mi.Window | None = None
    window: mi.Window | None = None

    state = mi.Text("Stopped.")
    view = mi.Text("Sidebar shown, zoom small.")
    log = mi.Text("Nothing chosen yet.")

    def say(what: str) -> Callable[[], None]:
        def chosen() -> None:
            log.text = f"Chose {what}."

        return chosen

    # GAP: a menu item's title, visibility, enabled state and check mark
    # can't follow a value, as Rust's signals have them: the whole menu is
    # set again each time one changes.
    def app_menus() -> None:
        # The app's menus, in every window but dialogs.
        mi.set_menu_bar(
            [
                mi.Submenu(
                    "File",
                    [
                        mi.MenuItem("Edit Notes…", edit, mi.Shortcut("e", PRIMARY)),
                        # Shown only once there's something in it.
                        *(
                            [
                                mi.Submenu(
                                    "Open Recent", [mi.MenuItem(r) for r in recent]
                                )
                            ]
                            if recent
                            else []
                        ),
                        mi.SEPARATOR,
                        mi.MenuItem(
                            "Settings…", open_settings, role=mi.MenuRole.SETTINGS
                        ),
                        mi.MenuItem("Exit", quit_app, role=mi.MenuRole.QUIT),
                    ],
                ),
                mi.Submenu(
                    "Help",
                    [
                        mi.MenuItem(
                            "About the Launcher", say("About"), role=mi.MenuRole.ABOUT
                        )
                    ],
                ),
            ]
        )

    def own_menus() -> None:
        # The Launcher's own menus: the window's the page is in.
        if window is None or window.is_destroyed:
            return
        machine: list[mi.MenuEntry] = [
            mi.MenuItem(
                "Pause" if running else "Start", start, mi.Shortcut("r", PRIMARY)
            )
        ]
        if running:
            machine.append(mi.MenuItem("Reset", say("Reset")))
        window.set_menu_bar(
            [
                mi.Submenu("Machine", machine),
                mi.Submenu(
                    "View",
                    [
                        mi.MenuItem(
                            "Show Sidebar", toggle_sidebar, check=checked(sidebar)
                        ),
                        mi.SEPARATOR,
                        mi.MenuItem(
                            "Small", lambda: zoom(False), check=checked(not large, True)
                        ),
                        mi.MenuItem(
                            "Large", lambda: zoom(True), check=checked(large, True)
                        ),
                    ],
                ),
            ]
        )

    def show_view() -> None:
        view.text = (
            f"Sidebar {'shown' if sidebar else 'hidden'}, "
            f"zoom {'large' if large else 'small'}."
        )

    def start() -> None:
        nonlocal running
        running = not running
        if running:
            recent.insert(0, f"Machine {len(recent) + 1}")
            app_menus()
        state.text = "Running." if running else "Stopped."
        own_menus()

    def toggle_sidebar() -> None:
        nonlocal sidebar
        sidebar = not sidebar
        show_view()
        own_menus()

    def zoom(to_large: bool) -> None:
        nonlocal large
        large = to_large
        show_view()
        own_menus()

    def quit_app() -> None:
        mi.show_alert("Quit the launcher?", buttons=["Quit", "Cancel"]).then(
            lambda answer: mi.exit() if answer == 0 else None
        )

    def edit() -> None:
        nonlocal editor
        if editor is not None:
            editor.present()
            return
        editor = mi.Window(
            "Editor",
            mi.Column(
                mi.TextInput(a11y_label="Notes", placeholder="Notes"),
                padding=mi.Spacing.XL,
                gap=mi.Spacing.MD,
            ),
        )
        editor.set_menu_bar(
            [
                mi.Submenu(
                    "Format",
                    [mi.MenuItem("Bold", say("Bold"), mi.Shortcut("b", PRIMARY))],
                )
            ]
        )

        @editor.destroyed.connect
        def closed() -> None:
            nonlocal editor
            editor = None

    def open_settings() -> None:
        nonlocal settings
        if settings is not None:
            settings.present()
            return

        def close() -> None:
            if settings is not None:
                settings.close()

        settings = mi.Window(
            "Settings",
            mi.Column(
                mi.Text("No menus here on Windows, GNOME and KDE."),
                mi.Row(mi.Button("Close", role=mi.ButtonRole.CANCEL, on_clicked=close)),
                padding=mi.Spacing.XL,
                gap=mi.Spacing.MD,
            ),
        )
        settings.set_modal(None, mi.Modality.APPLICATION)

        @settings.destroyed.connect
        def closed() -> None:
            nonlocal settings
            settings = None

    root = mi.Column(state, view, log, padding=mi.Spacing.XL, gap=mi.Spacing.MD)

    # GAP: a node can't hear when it's put in a window, as Rust's views
    # know theirs as they're built: the showcase adds the page once it's
    # built, so the window is read once that's done (posted).
    def attach() -> None:
        nonlocal window
        if not root.is_destroyed:
            window = window_of(root)
            own_menus()

    @root.destroyed.connect
    def clear() -> None:
        # The page goes: its menus and windows with it.
        for node in (editor, settings):
            if node is not None:
                destroy(node)
        mi.set_menu_bar([])
        # The window may be gone already, as the app ends.
        if window is not None and not window.is_destroyed:
            window.set_menu_bar([])

    app_menus()
    mi.post(attach)
    return root


def destroy(node: mi.Node) -> None:
    node.destroy()
