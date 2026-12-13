"""asyncio on the app's thread, as a guest of the platform's loop.

The platform's loop owns the thread (it must: macOS' main thread, WinUI's
run mode), so asyncio can't run its own loop there. It runs as a guest, as
Trio's guest mode does: a thread waits for what asyncio waits for (its
sockets and pipes, its next timer, a wake-up), and when something is
ready it posts to the app's thread (mimiPostEvent, which every platform
takes in run mode), where asyncio's own `_run_once` runs the ready
callbacks. Coroutines run on the app's thread, so they use nodes, and
`await` a Request.

The seam is the loop's selector: the loop's own `select` returns what the
waiter thread found, while registering goes to the real selector the
thread waits on. One of the two selects at a time.
"""

from __future__ import annotations

import asyncio
import selectors
import sys
import threading
from asyncio import events
from collections.abc import Mapping
from typing import Any, override

from ._core import APP

type _Events = list[tuple[selectors.SelectorKey, int]]


class _GuestSelector(selectors.BaseSelector):
    """What the loop calls its selector: the real one's registrations, and
    the events the waiter thread found."""

    def __init__(self, real: selectors.BaseSelector) -> None:
        self.real = real
        self.found: _Events = []

    @override
    def register(
        self, fileobj: Any, events: int, data: Any = None
    ) -> selectors.SelectorKey:
        return self.real.register(fileobj, events, data)

    @override
    def unregister(self, fileobj: Any) -> selectors.SelectorKey:
        return self.real.unregister(fileobj)

    @override
    def modify(
        self, fileobj: Any, events: int, data: Any = None
    ) -> selectors.SelectorKey:
        return self.real.modify(fileobj, events, data)

    @override
    def select(self, timeout: float | None = None) -> _Events:
        # The waiter thread waited; this hands over what it found.
        found, self.found = self.found, []
        return found

    @override
    def get_key(self, fileobj: Any) -> selectors.SelectorKey:
        return self.real.get_key(fileobj)

    @override
    def get_map(self) -> Mapping[Any, selectors.SelectorKey]:
        return self.real.get_map()

    @override
    def close(self) -> None:
        self.real.close()


class _Waiter(threading.Thread):
    """Waits on the real selector when the loop asks, and posts what it
    found to the app's thread."""

    def __init__(self, loop: GuestEventLoop) -> None:
        super().__init__(name="mitsuami asyncio waiter", daemon=True)
        self._loop = loop
        self._condition = threading.Condition()
        self._timeout: float | None = None
        self._asked = False
        self._stopping = False

    def wait(self, timeout: float | None) -> None:
        """Waits, on this thread, for I/O or `timeout` seconds (None: until
        something comes)."""
        with self._condition:
            self._timeout = timeout
            self._asked = True
            self._condition.notify()

    def stop(self) -> None:
        with self._condition:
            self._stopping = True
            self._condition.notify()

    @override
    def run(self) -> None:
        selector = self._loop._guest_selector.real
        while True:
            with self._condition:
                while not self._asked and not self._stopping:
                    self._condition.wait()
                if self._stopping:
                    return
                timeout, self._asked = self._timeout, False
            try:
                found = selector.select(timeout)
            except (OSError, ValueError):
                # The selector was closed as the app ended.
                return
            if not APP.post(lambda found=found: self._loop._tick(found)):
                return


class GuestEventLoop(asyncio.SelectorEventLoop):
    """The asyncio loop of a mitsuami app: it runs while `mitsuami.run`
    does, on the app's thread. `asyncio.get_running_loop()` gives it there,
    and tasks, `await`, `asyncio.sleep` and sockets work as in any loop.
    Don't run it yourself (`run_forever`, `asyncio.run`): the platform's
    loop drives it."""

    def __init__(self) -> None:
        self._guest_selector = _GuestSelector(selectors.DefaultSelector())
        super().__init__(self._guest_selector)
        self._waiter = _Waiter(self)
        # When the waiter's wait ends by itself (None: no wait asked; a tick
        # is coming), so a sooner callback knows to wake it.
        self._deadline: float | None = None
        self.set_exception_handler(_exception_handler)

    @override
    def run_forever(self) -> None:
        raise RuntimeError("mitsuami.run runs this loop: don't run it yourself")

    @override
    def run_until_complete(self, future: Any) -> Any:
        raise RuntimeError("mitsuami.run runs this loop: await in a task instead")

    @property
    def _base(self) -> Any:
        """The loop as asyncio's BaseEventLoop has it inside: `_run_once`,
        `_ready`, `_scheduled`, `_write_to_self`… The seam a guest loop
        needs, which typeshed doesn't describe, as it isn't public: Python
        3.13 added `_run_forever_setup` and `_run_forever_cleanup` for
        loops like this one."""
        return self

    def _start(self) -> None:
        """Makes it the running loop of this thread, as `run_forever` would,
        and starts waiting."""
        if sys.version_info >= (3, 13):
            self._base._run_forever_setup()
        else:
            self._base._check_closed()
            self._base._check_running()
            self._base._set_coroutine_origin_tracking(self._base._debug)
            self._old_hooks = sys.get_asyncgen_hooks()
            self._base._thread_id = threading.get_ident()
            sys.set_asyncgen_hooks(
                firstiter=self._base._asyncgen_firstiter_hook,
                finalizer=self._base._asyncgen_finalizer_hook,
            )
            events._set_running_loop(self)
        self._waiter.start()
        self._next()

    def _tick(self, found: _Events) -> None:
        """On the app's thread: one turn of asyncio, with what the waiter
        found."""
        if self.is_closed():
            return
        self._deadline = None
        self._guest_selector.found = found
        try:
            self._base._run_once()
        finally:
            self._next()

    def _next(self) -> None:
        """Waits for the next thing to do: now, if callbacks are ready
        (after the platform's own events), else until the next timer or
        I/O."""
        if self.is_closed():
            return
        if self._base._ready:
            APP.post(lambda: self._tick([]))
            return
        timeout: float | None = None
        if self._base._scheduled:
            timeout = max(0.0, self._base._scheduled[0]._when - self.time())
        self._deadline = float("inf") if timeout is None else self.time() + timeout
        self._waiter.wait(timeout)

    def _wake(self) -> None:
        """After the app's code ran on its thread (a handler, a timer):
        wakes the waiter if what it scheduled is due sooner than the
        waiter's wait ends."""
        if self._deadline is None or self.is_closed():
            return
        sooner = bool(self._base._ready) or (
            bool(self._base._scheduled)
            and self._base._scheduled[0]._when < self._deadline
        )
        if sooner:
            self._deadline = None
            self._base._write_to_self()

    def _finish(self) -> None:
        """The app ended: tasks still running are cancelled and given their
        turns to end, then the loop closes."""
        for task in asyncio.all_tasks(self):
            task.cancel()
        for _ in range(100):
            if not self._base._ready:
                break
            self._guest_selector.found = []
            self._base._run_once()
        self._waiter.stop()
        self._base._write_to_self()
        self._waiter.join(timeout=5)
        if sys.version_info >= (3, 13):
            self._base._run_forever_cleanup()
        else:
            self._base._stopping = False
            self._base._thread_id = None
            events._set_running_loop(None)
            self._base._set_coroutine_origin_tracking(False)
            sys.set_asyncgen_hooks(*self._old_hooks)
        self.close()


def _exception_handler(
    loop: asyncio.AbstractEventLoop, context: dict[str, Any]
) -> None:
    """An exception nothing handled (a task's nobody awaited, a callback's)
    ends the app as a handler's does, and `mitsuami.run` raises it."""
    error = context.get("exception")
    if isinstance(error, BaseException) and not isinstance(
        error, asyncio.CancelledError
    ):
        APP.fail(error)
    else:
        loop.default_exception_handler(context)
