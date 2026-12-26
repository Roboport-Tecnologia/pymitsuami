"""Signal: an event's handlers."""

from __future__ import annotations

from collections.abc import Callable

# How many times something its menus may read changed: the app's code ran for
# an event (a handler, a menu's action), or the user changed a control's
# value or a view's rows, heard or not. Any other event changed nothing.
_runs = 0


def ran() -> None:
    """The app's code ran for an event, or the user changed a value."""
    global _runs
    _runs += 1


def runs() -> int:
    return _runs


class Signal[**P]:
    """An event's handlers: `connect` one (also as a decorator), and it's
    called with the event's values, on the app's thread, in the order they
    were connected.

        @button.clicked.connect
        def count() -> None: ...
    """

    __slots__ = ("_changed", "_handlers")

    def __init__(self, changed: Callable[[bool], None] | None = None) -> None:
        self._handlers: list[Callable[P, object]] = []
        # Told when the first handler comes and the last goes: an event a
        # property turns on is on only while it has handlers.
        self._changed = changed

    def connect(self, handler: Callable[P, object]) -> Callable[P, object]:
        """Calls `handler` with each event, until disconnected; gives it back,
        so this is a decorator too."""
        self._handlers.append(handler)
        if len(self._handlers) == 1 and self._changed is not None:
            try:
                self._changed(True)
            except BaseException:
                self._handlers.pop()
                raise
        return handler

    def disconnect(self, handler: Callable[P, object]) -> None:
        """Stops calling `handler`. ValueError if it wasn't connected."""
        self._handlers.remove(handler)
        if not self._handlers and self._changed is not None:
            self._changed(False)

    def __len__(self) -> int:
        return len(self._handlers)

    def emit(self, *args: P.args, **kwargs: P.kwargs) -> None:
        if self._handlers:
            ran()
        # A copy: a handler may disconnect itself.
        for handler in list(self._handlers):
            handler(*args, **kwargs)
