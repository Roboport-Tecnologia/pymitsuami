"""A window with a button that counts its clicks.

examples/raw_counter.py is the same on the C API, as libmitsuami's
counter.c has it.

    python examples/counter.py
"""

from __future__ import annotations

import mitsuami as mi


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


def main() -> None:
    mi.run("com.example.Counter", "Counter", build)


if __name__ == "__main__":
    main()
