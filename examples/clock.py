"""A clock: an async `ready`, its label set every second by a loop that
awaits, on the app's thread, as asyncio's loop runs with the platform's.

    python examples/clock.py
"""

from __future__ import annotations

import asyncio
import time

import mitsuami as mi


async def ready() -> None:
    label = mi.Text(text_style=mi.TextStyle.TITLE)
    mi.Window(
        "Clock",
        mi.Column(label, padding=mi.Spacing.LG),
        size=(240, 0),
        sizing=mi.WindowSizing.FIT_CONTENT_HEIGHT,
    )
    while True:
        label.text = time.strftime("%H:%M:%S")
        await asyncio.sleep(1 - time.time() % 1)


if __name__ == "__main__":
    mi.run("com.example.Clock", "Clock", ready)
