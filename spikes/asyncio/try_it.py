"""Tries the asyncio guest on this platform, by hand.

    python spikes/asyncio/try_it.py

The window counts two clocks, both woken from the watcher's thread: an
`asyncio.sleep` loop, and a thread calling `call_soon_threadsafe`. Each
shows the longest it was ever late. What to try:

- Drag the window, resize it, hold the menu open, each for a few seconds.
  The counts should keep moving and "late" should stay small. If they
  freeze, posts don't arrive while the platform runs its own loop.
- "Run checks": sockets, a thread, a subprocess. On Windows the subprocess
  is expected to say NotImplementedError.
- "Busy for 2 s": 50 tasks that never wait. The window should still take
  clicks and drags, and "late" tells how much the 4 ms budget costs.

Closing the window prints the results, to paste back.
"""

from __future__ import annotations

import asyncio
import platform
import sys
import threading
import time

import guest as guest_module

import mitsuami as mi

PERIOD = 0.05


class Clock:
    """Counts ticks that should come every PERIOD, and the worst delay."""

    def __init__(self) -> None:
        self.count = 0
        self.late = 0.0
        self.last = time.monotonic()

    def tick(self) -> None:
        now = time.monotonic()
        self.late = max(self.late, now - self.last - PERIOD)
        self.last = now
        self.count += 1

    def reset(self) -> None:
        self.late = 0.0
        self.last = time.monotonic()

    def __str__(self) -> str:
        return f"{self.count} ticks, at most {self.late * 1000:.0f} ms late"


def main() -> None:
    guest = guest_module.install()
    ui = threading.get_ident()
    sleeping = Clock()
    threaded = Clock()
    results: list[str] = []
    closed = threading.Event()

    def build() -> None:
        loop = asyncio.get_running_loop()
        sleep_text = mi.Text("")
        thread_text = mi.Text("")
        result_text = mi.Text("Not checked yet")
        reset = mi.Button("Reset late")
        checks = mi.Button("Run checks")
        busy = mi.Button("Busy for 2 s")

        def show() -> None:
            sleep_text.text = f"asyncio.sleep: {sleeping}"
            thread_text.text = f"call_soon_threadsafe: {threaded}"

        async def sleep_clock() -> None:
            while True:
                await asyncio.sleep(PERIOD)
                sleeping.tick()
                show()

        def thread_clock() -> None:
            while not closed.wait(PERIOD):
                try:
                    loop.call_soon_threadsafe(threaded.tick)
                except RuntimeError:
                    return

        def note(line: str) -> None:
            results.append(line)
            result_text.text = "\n".join(results[-8:])

        @reset.clicked.connect
        def reset_clocks() -> None:
            note(f"reset after sleep: {sleeping}; threadsafe: {threaded}")
            sleeping.reset()
            threaded.reset()

        async def echo(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            writer.write((await reader.readline()).upper())
            await writer.drain()
            writer.close()

        async def run_checks() -> None:
            try:
                server = await asyncio.start_server(echo, "127.0.0.1", 0)
                port = server.sockets[0].getsockname()[1]
                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                writer.write(b"hello\n")
                note(f"tcp: {await reader.readline()!r}")
                writer.close()
                await writer.wait_closed()
                server.close()
                await server.wait_closed()
            except Exception as error:
                note(f"tcp: FAILED {error!r}")
            off = await asyncio.to_thread(lambda: threading.get_ident() != ui)
            note(f"to_thread ran off the app's thread: {off}")
            try:
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-c",
                    "print('child')",
                    stdout=asyncio.subprocess.PIPE,
                )
                out, _ = await process.communicate()
                note(f"subprocess: {out!r}")
            except NotImplementedError:
                note("subprocess: NotImplementedError")
            except Exception as error:
                note(f"subprocess: FAILED {error!r}")

        async def spin(seconds: float) -> None:
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                await asyncio.sleep(0)

        async def run_busy() -> None:
            sleeping.reset()
            threaded.reset()
            turns = guest.turns
            await asyncio.gather(*(spin(2.0) for _ in range(50)))
            note(
                f"busy 2 s: {guest.turns - turns} turns; "
                f"sleep: {sleeping}; threadsafe: {threaded}"
            )

        tasks: set[asyncio.Task[None]] = set()

        def start(coroutine: object) -> None:
            task = loop.create_task(coroutine)  # type: ignore[arg-type]
            tasks.add(task)
            task.add_done_callback(tasks.discard)

        checks.clicked.connect(lambda: start(run_checks()))
        busy.clicked.connect(lambda: start(run_busy()))
        mi.set_menu_bar(
            [mi.Submenu("Hold me open", [mi.MenuItem("Nothing to choose")])]
        )
        mi.Window(
            "asyncio guest",
            mi.Column(
                sleep_text,
                thread_text,
                mi.Row(reset, checks, busy, gap=mi.Spacing.MD),
                result_text,
                gap=mi.Spacing.MD,
                padding=mi.Spacing.LG,
            ),
            size=(560, 360),
        )
        start(sleep_clock())
        threading.Thread(target=thread_clock, daemon=True).start()

    try:
        mi.run("com.example.AsyncioGuest", "asyncio guest", build)
    finally:
        closed.set()
    guest.finish()
    print(f"{platform.platform()}, Python {platform.python_version()}")
    print(f"at close, sleep: {sleeping}; threadsafe: {threaded}")
    print(f"turns {guest.turns}, iterations {guest.iterations}, wakes {guest.wakes}")
    for line in results:
        print(line)


if __name__ == "__main__":
    main()
