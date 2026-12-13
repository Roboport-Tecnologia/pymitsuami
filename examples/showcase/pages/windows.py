"""Windows: mitsuami's examples/windows.rs.

- A launcher whose "Edit…" buttons open one machine window each, as
  2ksbox's launcher opens its windows.
- Closing a machine window with unsaved changes asks first; without
  changes, it closes.
- "Advanced…" in a machine window opens a dialog on that window: OK
  applies its changes to the machine window's form, Cancel (or Escape, or
  its close button) drops them. It closes with the machine window.
- A machine window's "Maximized" and "Resizable" switches maximize it (on
  macOS, zoom it) and keep the user from resizing it. Maximizing it from
  its title bar sets the switch.
- "About" opens a window that its close button closes.
- "Open machines as" picks how the machine windows open: plain windows,
  sheets on the launcher (`Modality.OWNER`), or windows that block the
  whole app (`Modality.APPLICATION`). It applies from the next opening.
  Escape closes a modal one, as it closes dialogs (asking first, with
  unsaved changes); a plain one ignores it.
  A dialog follows its content's height; a plain window has a fixed size,
  since macOS can open it as a tab of the launcher (always in full screen),
  and a tab takes its window's size.

The windows close as the page goes. The app's id, name and icon are
`mi.run`'s, which the showcase calls, so they aren't here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import mitsuami as mi

# What "Open machines as" offers, in its order.
MODALITIES: list[mi.Modality | None] = [
    None,
    mi.Modality.OWNER,
    mi.Modality.APPLICATION,
]


@dataclass
class Settings:
    """A machine's settings."""

    memory: int
    cpus: int


def window_of(node: mi.Node) -> mi.Window | None:
    """The window a node is in, if it's in one."""
    window = node.window
    return window if isinstance(window, mi.Window) else None


def destroy(node: mi.Node) -> None:
    node.destroy()


def number_input(
    label: str, minimum: int, maximum: int, value: int, step: int = 0
) -> mi.NumberInput:
    field = mi.NumberInput(label=label)
    field.set_range(minimum, maximum, step)
    field.value = value
    return field


def advanced_window(
    form: Settings, owner: mi.Window, applied: Callable[[], None]
) -> mi.Window:
    """The advanced settings of a machine window's form, in a dialog on that
    window. Its own draft starts from the form; OK copies it back, anything
    else drops it."""
    cpus = number_input("Processors", 1, 16, form.cpus)

    def ok() -> None:
        form.cpus = round(cpus.value)
        applied()
        window.close()

    content = mi.Column(
        mi.Row(
            mi.Text("Processors"), cpus, gap=mi.Spacing.MD, align_items=mi.Align.CENTER
        ),
        mi.Row(
            mi.Button(
                "Cancel",
                role=mi.ButtonRole.CANCEL,
                on_clicked=lambda: window.close(),
            ),
            mi.Button("OK", role=mi.ButtonRole.DEFAULT, on_clicked=ok),
            gap=mi.Spacing.SM,
            justify_content=mi.Justify.END,
        ),
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
    )
    window = mi.Window(
        "Advanced",
        content,
    )
    window.set_modal(owner, mi.Modality.OWNER)
    return window


def machine_window(
    name: str,
    saved: Settings,
    modality: mi.Modality | None,
    launcher: mi.Window | None,
    saved_changed: Callable[[], None],
) -> mi.Window:
    """One machine's settings, edited in a window of its own."""
    # What the form shows, apart from what's saved until "Save". Each
    # opening starts from what's saved.
    form = Settings(saved.memory, saved.cpus)
    advanced: mi.Window | None = None

    def unsaved() -> bool:
        return form != saved

    memory = number_input("Memory (MB)", 16, 512, form.memory, 16)
    cpus = mi.Text(f"Processors: {form.cpus}", grow=1)
    note = mi.Text("Changes take effect the next time the machine starts.")
    save_button = mi.Button("Save", role=mi.ButtonRole.DEFAULT)

    def changed() -> None:
        edited = unsaved()
        window.title = f"{name} (edited)" if edited else name
        cpus.text = f"Processors: {form.cpus}"
        note.hidden = not edited
        save_button.enabled = edited

    @memory.number_changed.connect
    def set_memory(value: float) -> None:
        form.memory = round(value)
        changed()

    def save() -> None:
        saved.memory, saved.cpus = form.memory, form.cpus
        saved_changed()
        window.close()

    def ask_to_close() -> None:
        if not unsaved():
            window.close()
            return

        def answered(answer: int | None) -> None:
            if answer == 0:
                save()
            elif answer == 2:
                window.close()

        mi.show_alert(
            f"Save the changes to {name}?",
            "Your changes are lost if you don't save them.",
            ["Save", "Cancel", "Don't Save"],
            style=mi.AlertStyle.WARNING,
            window=window,
        ).then(answered)

    def open_advanced() -> None:
        nonlocal advanced
        if advanced is not None:
            advanced.present()
            return
        advanced = advanced_window(form, window, changed)

        @advanced.destroyed.connect
        def closed() -> None:
            nonlocal advanced
            advanced = None

    maximized = mi.Switch("Maximized")
    resizable = mi.Switch("Resizable", checked=True)
    content = mi.Column(
        mi.Row(
            mi.Text("Memory (MB)"),
            memory,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(
            cpus,
            mi.Button("Advanced…", on_clicked=open_advanced),
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        mi.Row(
            mi.Text("Maximized"),
            maximized,
            mi.Text("Resizable"),
            resizable,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        note,
        mi.Row(
            mi.Button("Cancel", role=mi.ButtonRole.CANCEL, on_clicked=ask_to_close),
            save_button,
            gap=mi.Spacing.SM,
            justify_content=mi.Justify.END,
        ),
        padding=mi.Spacing.XL,
        gap=mi.Spacing.LG,
    )
    # A dialog is as tall as what it shows: it grows for the note. A plain
    # window has a size of its own: macOS can open it as a tab of the
    # launcher, which would follow its height.
    if modality is None:
        window = mi.Window(name, content, size=(360, 260))
    else:
        window = mi.Window(
            name,
            content,
            size=(360, 0),
            sizing=mi.WindowSizing.FOLLOW_CONTENT_HEIGHT,
        )
        window.set_modal(launcher, modality)
    save_button.clicked.connect(save)
    window.close_requested.connect(ask_to_close)
    maximized.toggled.connect(lambda on: setattr(window, "maximized", on))
    resizable.toggled.connect(lambda on: setattr(window, "resizable", on))
    window.maximized_changed.connect(lambda on: setattr(maximized, "checked", on))

    @window.destroyed.connect
    def closed() -> None:
        # The dialog on it closes with it.
        if advanced is not None:
            destroy(advanced)

    changed()
    return window


def machine_row(
    name: str,
    saved: Settings,
    open_as: Callable[[], mi.Modality | None],
    windows: list[mi.Window],
) -> mi.Node:
    summary = mi.Text("")
    edit = mi.Button("Edit…")

    def show_saved() -> None:
        summary.text = f"{saved.memory} MB, {saved.cpus} CPU"

    row = mi.Row(
        mi.Text(name, grow=1),
        summary,
        edit,
        gap=mi.Spacing.MD,
        align_items=mi.Align.CENTER,
    )

    @edit.clicked.connect
    def open_window() -> None:
        window = machine_window(name, saved, open_as(), window_of(row), show_saved)
        windows.append(window)
        edit.enabled = False

        @window.destroyed.connect
        def closed() -> None:
            windows.remove(window)
            if not edit.is_destroyed:
                edit.enabled = True

    show_saved()
    return row


def page() -> mi.Node:
    windows: list[mi.Window] = []
    open_as = mi.Select(
        label="Open machines as",
        options=["Plain windows", "Blocking this window", "Blocking the app"],
        selected=1,
    )

    def modality() -> mi.Modality | None:
        return MODALITIES[open_as.selected]

    def about() -> None:
        for window in windows:
            if window.title == "About":
                window.present()
                return
        window = mi.Window(
            "About",
            mi.Column(
                mi.Text("mitsuami", text_style=mi.TextStyle.HEADLINE),
                mi.Text("Windows opened while the app runs."),
                padding=mi.Spacing.XL,
                gap=mi.Spacing.SM,
            ),
        )
        windows.append(window)
        window.destroyed.connect(lambda: windows.remove(window))

    root = mi.Column(
        mi.Text("Machines", text_style=mi.TextStyle.TITLE),
        mi.Row(
            # A sheet on macOS; elsewhere a dialog that blocks this window
            # (GTK's block the whole app).
            mi.Text("Open machines as"),
            open_as,
            gap=mi.Spacing.MD,
            align_items=mi.Align.CENTER,
        ),
        machine_row("Windows 98", Settings(64, 1), modality, windows),
        machine_row("Windows XP", Settings(256, 2), modality, windows),
        mi.Row(mi.Button("About", on_clicked=about), justify_content=mi.Justify.END),
        padding=mi.Spacing.XL,
        gap=mi.Spacing.MD,
    )

    @root.destroyed.connect
    def close_all() -> None:
        # The page's windows go with it, as Rust's go with their view.
        for window in list(windows):
            destroy(window)

    return root
