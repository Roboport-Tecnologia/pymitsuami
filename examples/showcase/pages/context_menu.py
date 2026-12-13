"""Context menu: mitsuami's examples/context_menu.rs.

Right-click (Control-click on a Mac, press and hold on a touch screen, the
menu key or Shift+F10 on a focused control) to show each menu as the
platform shows them.

- A machine list whose rows each have a menu: a title that changes, an
  item disabled while the machine runs, a submenu of radio items, a check
  item, separators.
- A list whose menus are built as they open (`build_menu`), from the
  selection then: a selected row's menu deletes every selected machine
  ("Delete 2 Machines"), another row's only its own. Select several with
  Shift or Command (Control).
- A box with a menu, over its text but not over the button in it, which
  has its own.
- A text field with none of ours: the platform's Cut, Copy and Paste.
"""

from __future__ import annotations

from dataclasses import dataclass

import mitsuami as mi
from showcase.common import heading
from showcase.common import page as page_of


@dataclass(frozen=True)
class Machine:
    id: int
    name: str


def radio(on: bool) -> mi.MenuCheck:
    return mi.MenuCheck.RADIO_ON if on else mi.MenuCheck.RADIO_OFF


def machines() -> mi.Node:
    all_machines = [
        Machine(1, "Windows 98"),
        Machine(2, "Windows 2000"),
        Machine(3, "Windows XP"),
    ]
    running: int | None = None
    by_newest = False
    details = False
    # The rows shown now, by machine: their texts that follow the state.
    shown: dict[int, tuple[mi.Text, mi.Text]] = {}

    def refresh() -> None:
        ordered = (
            sorted(all_machines, key=lambda m: -m.id)
            if by_newest
            else sorted(all_machines, key=lambda m: m.name)
        )
        machine_list.items = ordered
        for id, (number, state) in list(shown.items()):
            if number.is_destroyed:
                del shown[id]
                continue
            number.hidden = not details
            state.hidden = running != id

    def menu(machine: Machine) -> list[mi.MenuEntry]:
        # Built as it opens, so its title and enabled state are the state's
        # then, as Rust's follow their signals.
        id = machine.id
        is_running = running == id

        def start_or_stop() -> None:
            nonlocal running
            running = None if is_running else id
            refresh()

        def duplicate() -> None:
            next_id = max((m.id for m in all_machines), default=0) + 1
            all_machines.append(Machine(next_id, f"{machine.name} copy"))
            refresh()

        def sort(newest: bool) -> None:
            nonlocal by_newest
            by_newest = newest
            refresh()

        def toggle_details() -> None:
            nonlocal details
            details = not details
            refresh()

        def delete() -> None:
            all_machines[:] = [m for m in all_machines if m.id != id]
            refresh()

        return [
            mi.MenuItem("Stop" if is_running else "Start", start_or_stop),
            mi.MenuItem("Duplicate", duplicate),
            mi.SEPARATOR,
            mi.Submenu(
                "Sort By",
                [
                    mi.MenuItem(
                        "Name", lambda: sort(False), check=radio(not by_newest)
                    ),
                    mi.MenuItem("Newest", lambda: sort(True), check=radio(by_newest)),
                ],
            ),
            mi.MenuItem(
                "Show Details",
                toggle_details,
                check=mi.MenuCheck.CHECKBOX_ON
                if details
                else mi.MenuCheck.CHECKBOX_OFF,
            ),
            mi.SEPARATOR,
            mi.MenuItem("Delete", delete, disabled=is_running),
        ]

    def row(machine: Machine) -> mi.Node:
        number = mi.Text(
            f"#{machine.id}", text_style=mi.TextStyle.CAPTION, hidden=not details
        )
        state = mi.Text(
            "Running", text_style=mi.TextStyle.CAPTION, hidden=running != machine.id
        )
        shown[machine.id] = (number, state)
        node = mi.Row(
            mi.Text(machine.name, grow=1),
            number,
            state,
            padding=mi.Edges.symmetric(0, 8),
            height=28,
            align_items=mi.Align.CENTER,
            gap=8,
        )
        node.build_menu(lambda: menu(machine))
        return node

    machine_list = mi.ListView(build=row, key=lambda m: m.id, height=160)
    refresh()
    return mi.Column(heading("Machines"), machine_list, gap=mi.Spacing.SM)


def selection() -> mi.Node:
    """Menus that act on the selection, read as each opens."""
    all_machines = [
        Machine(1, "Windows 98"),
        Machine(2, "Windows XP"),
        Machine(3, "Windows 7"),
    ]

    def menu(machine: Machine) -> list[mi.MenuEntry]:
        chosen = machine_list.selected
        doomed = chosen if machine in chosen else (machine,)
        title = (
            f"Delete {machine.name}"
            if len(doomed) == 1
            else f"Delete {len(doomed)} Machines"
        )
        return [mi.MenuItem(title, lambda: machine_list.remove(*doomed))]

    def row(machine: Machine) -> mi.Node:
        node = mi.Row(
            mi.Text(machine.name),
            padding=mi.Edges.symmetric(0, 8),
            height=28,
            align_items=mi.Align.CENTER,
        )
        node.build_menu(lambda: menu(machine))
        return node

    machine_list = mi.ListView(
        all_machines,
        build=row,
        key=lambda m: m.id,
        selection_mode=mi.SelectionMode.MULTIPLE,
        height=120,
    )
    return mi.Column(heading("The selection"), machine_list, gap=mi.Spacing.SM)


def boxes() -> mi.Node:
    said = mi.Text("Nothing chosen yet", grow=1)
    button = mi.Button("Button")
    button.set_menu(
        [
            mi.MenuItem(
                "The Button's Item", lambda: setattr(said, "text", "The button's item")
            )
        ]
    )
    box = mi.Row(
        said,
        button,
        gap=mi.Spacing.MD,
        padding=mi.Spacing.MD,
        align_items=mi.Align.CENTER,
    )
    box.set_menu(
        [mi.MenuItem("The Box's Item", lambda: setattr(said, "text", "The box's item"))]
    )
    return mi.Column(
        heading("A box and a button"),
        box,
        mi.TextInput(placeholder="The platform's own menu"),
        gap=mi.Spacing.SM,
    )


def page() -> mi.Node:
    return page_of(machines(), selection(), boxes())
