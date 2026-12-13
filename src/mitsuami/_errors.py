"""MitsuamiError: a call mitsuami refused, with the library's own words."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import override

from ._enums import DebugMessageSeverityFlags, Result


@dataclass(frozen=True, slots=True)
class DebugMessage:
    """A message from the library: why a call failed, or a warning."""

    severity: DebugMessageSeverityFlags
    id: str
    """What was found (`MIMI-SetTextProperty-kind`): it never changes meaning,
    while the words may. What to test for."""
    function: str
    text: str
    result: Result

    @override
    def __str__(self) -> str:
        return f"mitsuami: {self.function}: {self.text}"


class MitsuamiError(Exception):
    """A call mitsuami refused: a programming mistake (a property its kind
    doesn't take, the wrong thread, a node already destroyed) or something
    the platform couldn't do. Its message is the library's own, from the
    debug messenger."""

    def __init__(
        self,
        result: Result,
        function: str,
        message: str | None = None,
        message_id: str | None = None,
    ) -> None:
        text = message if message is not None else result.name
        super().__init__(f"{function}: {text} ({result.name})")
        self.result = result
        """The code the call returned."""
        self.function = function
        """The C function that failed."""
        self.message_id = message_id
        """The messenger's id for what went wrong, or None if it said
        nothing."""


# The messenger is called on the thread of the call it's about, before the
# call returns: the error it heard last on this thread is that call's.
_last = threading.local()


def remember(message: DebugMessage) -> None:
    _last.error = message


def check(result: int, function: str) -> int:
    """Raises MitsuamiError for a failed result, with the message the
    library gave for it; returns a result that succeeded."""
    if result >= 0:
        return result
    last = getattr(_last, "error", None)
    _last.error = None
    if isinstance(last, DebugMessage) and last.result == result:
        raise MitsuamiError(Result(result), last.function, last.text, last.id)
    raise MitsuamiError(Result(result), function)
