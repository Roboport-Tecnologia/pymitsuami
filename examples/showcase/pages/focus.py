"""Focus: mitsuami's examples/focus.rs.

Focus from code.

- A form's buttons focus a field, as a click or Tab would: the one left
  empty, say, after a failed Save.
- A file name's field, with buttons that select its name without the
  extension (as file managers do to rename), the extension, or all of it.
  What's typed then replaces the selection. Characters are counted as
  people see them, so the emoji in the name is one.
- Rename… opens a dialog whose field is focused with the name selected as
  it opens.
"""

from __future__ import annotations

import contextlib

import mitsuami as mi

# What mimiSelectText takes to select to the end, however long.
END = 0xFFFFFFFF


def window_of(node: mi.Node) -> mi.Window | None:
    """The window a node is in, up its parents."""
    parent = node.parent
    while parent is not None:
        if isinstance(parent, mi.Window):
            return parent
        parent = parent.parent
    return None


def graphemes(text: str) -> int:
    """How many characters people see in `text`, as select_text counts."""
    return mi.count_graphemes(text)


def parts(name: str) -> tuple[int, int]:
    """A name's length in characters, and where its extension starts."""
    length = graphemes(name)
    dot = name.rfind(".")
    stem = graphemes(name[:dot]) if dot > 0 else length
    return length, stem


def form() -> mi.Node:
    name_field = mi.TextInput(a11y_label="Name", placeholder="Name")
    email_field = mi.TextInput(a11y_label="Email", placeholder="Email")
    status = mi.Text(
        "", text_color=mi.Color.of_semantic(mi.SemanticColor.SECONDARY_LABEL)
    )

    def save() -> None:
        if not name_field.text.strip():
            status.text = "A name is needed."
            name_field.focus()
        elif not email_field.text.strip():
            status.text = "An email address is needed."
            email_field.focus()
        else:
            status.text = "Saved."

    return mi.Group(
        mi.Column(
            name_field,
            email_field,
            mi.Row(
                mi.Button("Focus Name", on_clicked=name_field.focus),
                mi.Button("Focus Email", on_clicked=email_field.focus),
                mi.Button("Save", role=mi.ButtonRole.DEFAULT, on_clicked=save),
                status,
                gap=mi.Spacing.SM,
                align_items=mi.Align.CENTER,
            ),
            gap=mi.Spacing.SM,
        ),
        title="Focus a field",
    )


def selection() -> mi.Node:
    field = mi.TextInput("🌅 Sunrise.2026.jpeg", a11y_label="File name")

    def stem() -> None:
        _, end = parts(field.text)
        field.select_text(0, end)

    def extension() -> None:
        length, end = parts(field.text)
        field.select_text(min(end + 1, length), length)

    return mi.Group(
        mi.Column(
            field,
            mi.Row(
                mi.Button("Select Name", on_clicked=stem),
                mi.Button("Select Extension", on_clicked=extension),
                mi.Button("Select All", on_clicked=lambda: field.select_text(0, END)),
                gap=mi.Spacing.SM,
            ),
            gap=mi.Spacing.SM,
        ),
        title="Select part of a field",
    )


def dialog() -> mi.Node:
    file = mi.Text("Quarterly report.pdf", grow=1)
    dialog_window: mi.Window | None = None

    def open_dialog() -> None:
        nonlocal dialog_window
        if dialog_window is not None:
            dialog_window.present()
            return
        draft = mi.TextInput(file.text, a11y_label="New name")
        rename = mi.Button("Rename", role=mi.ButtonRole.DEFAULT)

        def close() -> None:
            if dialog_window is not None:
                dialog_window.close()

        def commit() -> None:
            if not draft.text.strip():
                return
            file.text = draft.text
            close()

        draft.text_changed.connect(
            lambda text: setattr(rename, "enabled", bool(text.strip()))
        )
        draft.submitted.connect(commit)
        rename.clicked.connect(commit)
        dialog_window = mi.Window(
            "Rename",
            mi.Column(
                mi.Text("New name:"),
                draft,
                mi.Row(
                    mi.Button("Cancel", role=mi.ButtonRole.CANCEL, on_clicked=close),
                    rename,
                    gap=mi.Spacing.SM,
                    justify_content=mi.Justify.END,
                ),
                padding=mi.Spacing.XL,
                gap=mi.Spacing.MD,
            ),
            size=(360, 0),
            sizing=mi.WindowSizing.FIT_CONTENT_HEIGHT,
        )
        dialog_window.set_modal(window_of(row), mi.Modality.OWNER)
        # As it opens: the field focused, the name selected.
        draft.select_text(0, parts(draft.text)[1])

        @dialog_window.destroyed.connect
        def closed() -> None:
            nonlocal dialog_window
            dialog_window = None

    row = mi.Row(
        file,
        mi.Button("Rename…", on_clicked=open_dialog),
        gap=mi.Spacing.MD,
        align_items=mi.Align.CENTER,
    )

    @row.destroyed.connect
    def close_dialog() -> None:
        # The dialog goes with the page. The window may be gone already, as
        # the app ends, with nothing to tell.
        if dialog_window is not None:
            with contextlib.suppress(mi.MitsuamiError):
                dialog_window.destroy()

    return mi.Group(row, title="Focus as a dialog opens")


def page() -> mi.Node:
    return mi.Column(
        form(), selection(), dialog(), padding=mi.Spacing.XL, gap=mi.Spacing.LG
    )
