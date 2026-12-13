"""Password input: mitsuami's examples/password_input.rs.

- A sign-in form: Return in the password field signs in.
- A playground: a new password and its confirmation, which must match
  (the confirmation has an error while they don't, marked red on GTK),
  and a switch to turn the fields off.
- A raw platform setting (a native tweak). Password fields have no
  semantic options past a text field's: how each platform hides the
  text, and whether it can show it, is its own.
"""

from __future__ import annotations

import mitsuami as mi
from showcase.common import caption, not_ported, section
from showcase.common import page as page_of


def form_grid(*cells: mi.Node) -> mi.Grid:
    return mi.Grid(
        *cells,
        columns=[mi.Track.max_content(), mi.Track.fr()],
        column_gap=mi.Spacing.MD,
        row_gap=mi.Spacing.SM,
        align_items=mi.Align.CENTER,
    )


def sign_in() -> mi.Node:
    user = mi.TextInput(a11y_label="User", placeholder="Name or email")
    password = mi.PasswordInput(a11y_label="Password", placeholder="Required")
    status = caption("Press Return in the password field to sign in")
    status.grow = 1
    button = mi.Button("Sign in", role=mi.ButtonRole.DEFAULT, enabled=False)

    def submit() -> None:
        if password.text:
            name = user.text
            status.text = f"Signed in as {name}" if name else "Signed in"

    password.submitted.connect(submit)
    button.clicked.connect(submit)
    password.text_changed.connect(lambda text: setattr(button, "enabled", text != ""))
    return section(
        "Sign in",
        form_grid(mi.Text("User"), user, mi.Text("Password"), password),
        mi.Row(status, button, gap=mi.Spacing.MD, align_items=mi.Align.CENTER),
    )


def playground() -> mi.Node:
    """Two fields, and what they say together."""
    new = mi.PasswordInput(a11y_label="New password")
    confirm = mi.PasswordInput(a11y_label="Confirm password")
    status = caption("Type a new password")

    def update(_: str = "") -> None:
        n, c = new.text, confirm.text
        confirm.error = "The passwords don't match" if c and n != c else ""
        length = len(n)
        if not n:
            status.text = "Type a new password"
        elif not c:
            status.text = f"{length} characters; now confirm it"
        elif n == c:
            status.text = f"{length} characters; they match"
        else:
            status.text = f"{length} characters; they don't match"

    new.text_changed.connect(update)
    confirm.text_changed.connect(update)
    enabled = mi.Switch("Enabled", checked=True)

    @enabled.toggled.connect
    def enable(on: bool) -> None:
        new.enabled = on
        confirm.enabled = on

    return section(
        "Try it",
        form_grid(
            mi.Text("New"),
            new,
            mi.Text("Confirm"),
            confirm,
            mi.Text("Enabled"),
            enabled,
        ),
        status,
    )


def platform_option() -> mi.Node:
    """A setting only this platform has, straight on the native field."""
    return section(
        "A platform option",
        mi.PasswordInput("correct horse", a11y_label="Plain"),
        not_ported("a raw platform setting (a native tweak): step 5's extensions"),
    )


def page() -> mi.Node:
    return page_of(sign_in(), playground(), platform_option())
