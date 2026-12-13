"""asyncio on the app's thread: tasks, sleeps, sockets, requests awaited."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable

import pytest
import ui

import mitsuami as mi


def run(main: Callable[[], object]) -> None:
    mi.run("com.example.Test", "Test", main, extensions=[ui.TESTING])


def test_an_async_ready_awaits_sleeps_and_requests() -> None:
    seen: list[object] = []

    async def ready() -> None:
        thread = threading.get_ident()
        mi.Window("Test", mi.Column(mi.Text("Async")), size=(200, 100))
        await asyncio.sleep(0.05)
        await mi.set_clipboard_text("awaited")
        text = await mi.get_clipboard_text()
        seen.extend([text, threading.get_ident() == thread])
        mi.exit()

    run(ready)
    assert seen == ["awaited", True]


def test_a_task_started_by_a_handler_updates_the_ui() -> None:
    seen: list[str] = []

    async def ready() -> None:
        label = mi.Text("Idle")
        button = mi.Button("Load")

        async def load() -> None:
            label.text = "Loading"
            await asyncio.sleep(0.05)
            label.text = "Loaded"

        tasks: list[asyncio.Task[None]] = []
        button.clicked.connect(lambda: tasks.append(asyncio.create_task(load())))
        window = mi.Window("Test", mi.Column(label, button), size=(200, 100))
        await asyncio.sleep(0.05)
        ui.click(ui.by_text(window, "Load"))
        await tasks[0]
        seen.append(ui.name(ui.by_text(window, "Loaded")))
        mi.exit()

    run(ready)
    assert seen == ["Loaded"]


def test_sockets_wait_off_the_apps_thread() -> None:
    seen: list[bytes] = []

    async def ready() -> None:
        mi.Window("Test", size=(200, 100))

        async def echo(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            writer.write(await reader.readline())
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"ping\n")
        seen.append(await asyncio.wait_for(reader.readline(), 5))
        writer.close()
        server.close()
        await server.wait_closed()
        mi.exit()

    run(ready)
    assert seen == [b"ping\n"]


def test_another_thread_reaches_the_loop() -> None:
    seen: list[bool] = []

    async def ready() -> None:
        mi.Window("Test", size=(200, 100))
        loop = asyncio.get_running_loop()
        here = threading.get_ident()
        arrived = loop.create_future()

        def worker() -> None:
            loop.call_soon_threadsafe(
                lambda: arrived.set_result(threading.get_ident() == here)
            )

        threading.Thread(target=worker).start()
        seen.append(await asyncio.wait_for(arrived, 5))
        mi.exit()

    run(ready)
    assert seen == [True]


def test_a_tasks_exception_ends_the_run() -> None:
    async def ready() -> None:
        mi.Window("Test", size=(200, 100))
        await asyncio.sleep(0.01)
        raise KeyError("from a task")

    with pytest.raises(KeyError, match="from a task"):
        run(ready)


def test_cancelling_a_task_cancels_its_request() -> None:
    seen: list[object] = []

    async def ready() -> None:
        window = mi.Window("Test", size=(200, 100))
        await asyncio.sleep(0.05)
        alert = mi.show_alert("Sure?", window=window)
        task = asyncio.create_task(asyncio.wait_for(alert, 0.1))
        with pytest.raises(TimeoutError):
            await task
        await asyncio.sleep(0.05)
        seen.extend([alert.done(), type(alert.exception()).__name__])
        mi.exit()

    run(ready)
    assert seen == [True, "RequestCancelledError"]


def test_tasks_left_at_the_end_are_cancelled() -> None:
    ended: list[str] = []

    async def forever() -> None:
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            ended.append("cancelled")
            raise

    async def ready() -> None:
        mi.Window("Test", size=(200, 100))
        asyncio.get_running_loop().create_task(forever())
        await asyncio.sleep(0.05)
        mi.exit()

    run(ready)
    assert ended == ["cancelled"]
