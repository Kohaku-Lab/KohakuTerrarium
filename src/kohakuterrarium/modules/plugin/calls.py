"""What a plugin learns about a finished call, and how it can end the turn."""

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class CallEnd:
    """One tool or sub-agent call of the model that is over.

    ``ran`` is false for a call that was refused or could not start.
    """

    kind: Literal["tool", "subagent"]
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    ran: bool = True
    success: bool = True
    error: str = ""


@dataclass(frozen=True)
class StopTurn:
    """End the turn once the model has its results; the agent keeps running.

    ``reason`` is the line the user reads. ``parts`` holds what it is made of,
    a ``code`` and its values, for a page that says it in the user's language. With a
    ``note``, of a kind in ``session.file_note``, the user reads that quiet line instead,
    and the creature goes on with the turn once something else lets it.
    """

    reason: str
    parts: dict[str, Any] = field(default_factory=dict)
    note: dict[str, Any] | None = None
