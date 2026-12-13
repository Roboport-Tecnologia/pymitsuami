"""The asyncio guest of docs/ARCHITECTURE.md §5.1, as a spike: enough to
try the design on a platform, not the binding's code. It reaches into
`mitsuami._app` to wrap the dispatch of events, which the real one won't
need to."""

from __future__ import annotations

import asyncio
import contextlib
import selectors
import socket
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import mitsuami as mi
from mitsuami import _app

READ, WRITE = selectors.EVENT_READ, selectors.EVENT_WRITE

type Found = list[tuple[int, int]]
type Op = tuple[str, int, int]


def fd_of(fileobj: Any) -> int:
    return fileobj if isinstance(fileobj, int) else int(fileobj.fileno())


class _Map(Mapping[Any, selectors.SelectorKey]):
    def __init__(self, keys: dict[int, selectors.SelectorKey]) -> None:
        self._keys = keys

    def __len__(self) -> int:
        return len(self._keys)

    def __iter__(self) -> Iterator[int]:
        return iter(self._keys)

    def __getitem__(self, fileobj: Any) -> selectors.SelectorKey:
        try:
            return self._keys[fd_of(fileobj)]
        except (ValueError, AttributeError):
            raise KeyError(fileobj) from None


class GuestSelector(selectors.BaseSelector):
    """What the loop takes as its selector. It waits for nothing: `select`
    hands over what the watcher found, notes how long the loop could
    sleep, and stops the loop after this iteration."""

    def __init__(self, guest: Guest) -> None:
        self.guest = guest
        self.keys: dict[int, selectors.SelectorKey] = {}
        self.map = _Map(self.keys)
        self.ops: list[Op] = []
        self.found: Found = []
        self.timeout: float | None = None
        self.dispatch: Callable[[], object] | None = None
        self.error: BaseException | None = None
        self.busy = False
        # The real selector, once the platform's loop has ended.
        self.direct: selectors.BaseSelector | None = None

    def register(
        self, fileobj: Any, events: int, data: Any = None
    ) -> selectors.SelectorKey:
        if not events or events & ~(READ | WRITE):
            raise ValueError(events)
        fd = fd_of(fileobj)
        if fd in self.keys:
            raise KeyError(fileobj)
        key = self.keys[fd] = selectors.SelectorKey(fileobj, fd, events, data)
        if self.direct is not None:
            self.direct.register(fd, events)
        else:
            self.ops.append(("register", fd, events))
        return key

    def unregister(self, fileobj: Any) -> selectors.SelectorKey:
        key = self.keys.pop(fd_of(fileobj))
        if self.direct is not None:
            self.direct.unregister(key.fd)
        else:
            self.ops.append(("unregister", key.fd, 0))
        return key

    def get_map(self) -> Mapping[Any, selectors.SelectorKey]:
        return self.map

    def close(self) -> None:
        self.keys.clear()

    def select(
        self, timeout: float | None = None
    ) -> list[tuple[selectors.SelectorKey, int]]:
        if self.direct is not None:
            return [
                (self.keys[key.fd], events)
                for key, events in self.direct.select(timeout)
                if key.fd in self.keys
            ]
        self.timeout = timeout
        dispatch, self.dispatch = self.dispatch, None
        self.busy = timeout == 0 or dispatch is not None or bool(self.found)
        if dispatch is not None:
            try:
                dispatch()
            except BaseException as error:
                self.error = error
        self.guest.loop.stop()
        found, self.found = self.found, []
        ready = []
        for fd, events in found:
            key = self.keys.get(fd)
            if key is not None and events & key.events:
                ready.append((key, events & key.events))
        return ready


class Guest:
    BUDGET = 0.004
    """Seconds of asyncio's work before a turn gives way to the platform."""

    def __init__(self) -> None:
        self.selector = GuestSelector(self)
        self.loop = asyncio.SelectorEventLoop(self.selector)
        self.real = selectors.DefaultSelector()
        self.wake_r, self.wake_w = socket.socketpair()
        self.wake_r.setblocking(False)
        self.wake_w.setblocking(False)
        self.real.register(self.wake_r, READ)
        self.cond = threading.Condition()
        self.ops: list[Op] = []
        self.deadline: float | None = None
        self.go = False
        self.stopping = False
        self.found: Found = []
        self.in_turn = False
        self.turns = 0
        self.iterations = 0
        self.wakes = 0
        self.thread = threading.Thread(
            target=self._watch, name="asyncio watcher", daemon=True
        )
        self.thread.start()

    def _apply(self, ops: list[Op]) -> None:
        for name, fd, events in ops:
            with contextlib.suppress(KeyError, ValueError, OSError):
                if name == "register":
                    self.real.register(fd, events)
                else:
                    self.real.unregister(fd)

    def _wake(self) -> None:
        # Full means a wake-up is waiting already.
        with contextlib.suppress(BlockingIOError):
            self.wake_w.send(b"\0")

    def _watch(self) -> None:
        """The watcher's thread: waits on the real selector between turns."""
        while True:
            with self.cond:
                while not self.go and not self.stopping:
                    self.cond.wait()
                if self.stopping:
                    return
                ops, self.ops = self.ops, []
                deadline = self.deadline
            self._apply(ops)
            timeout = None
            if deadline is not None:
                timeout = max(0.0, deadline - time.monotonic())
            found: Found = []
            for key, events in self.real.select(timeout):
                if key.fileobj is self.wake_r:
                    with contextlib.suppress(BlockingIOError):
                        self.wake_r.recv(4096)
                else:
                    found.append((key.fd, events))
            due = deadline is not None and time.monotonic() >= deadline
            if found or due:
                with self.cond:
                    self.go = False
                    self.found = found
                    self.deadline = None
                try:
                    mi.post(self.turn)
                except RuntimeError:
                    return

    def turn(self, dispatch: Callable[[], object] | None = None) -> None:
        """On the app's thread: asyncio's iterations until it has nothing
        to do, `dispatch` (an event's handlers) run inside the first."""
        if self.in_turn:
            if dispatch is not None:
                dispatch()
            return
        self.in_turn = True
        self.turns += 1
        selector = self.selector
        try:
            with self.cond:
                selector.found, self.found = self.found, []
            selector.dispatch = dispatch
            end = time.monotonic() + self.BUDGET
            while True:
                self.iterations += 1
                self.loop.run_forever()
                if selector.error is not None:
                    error, selector.error = selector.error, None
                    raise error
                if not selector.busy or time.monotonic() > end:
                    break
            if selector.busy:
                mi.post(self.turn)
                return
            deadline = None
            if selector.timeout is not None:
                deadline = time.monotonic() + selector.timeout
            with self.cond:
                old = self.deadline
                sooner = deadline is not None and (
                    old is None or deadline < old - 0.0005
                )
                wake = self.go and (bool(selector.ops) or sooner)
                if not self.go or sooner:
                    self.deadline = deadline
                self.ops += selector.ops
                selector.ops = []
                self.go = True
                self.cond.notify()
            if wake:
                self.wakes += 1
                self._wake()
        finally:
            self.in_turn = False

    def finish(self) -> None:
        """After `mi.run` returned: cancels what's left and closes the loop."""
        with self.cond:
            self.stopping = True
            self.cond.notify()
        self._wake()
        self.thread.join()
        self._apply(self.ops + self.selector.ops)
        self.real.unregister(self.wake_r)
        self.selector.direct = self.real
        loop = self.loop
        tasks = asyncio.all_tasks(loop)
        for task in tasks:
            task.cancel()
        if tasks:
            loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
        loop.run_until_complete(loop.shutdown_asyncgens())
        loop.run_until_complete(loop.shutdown_default_executor())
        loop.close()
        self.real.close()
        self.wake_r.close()
        self.wake_w.close()


def install() -> Guest:
    """Makes every event a turn, its handlers run inside the loop."""
    guest = Guest()
    original = _app._dispatch
    _app._dispatch = lambda event: guest.turn(lambda: original(event))
    return guest
