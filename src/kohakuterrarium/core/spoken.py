"""The words of one turn, put together from the pieces they come in."""

from collections.abc import Mapping
from typing import Any

_PARAGRAPH = 2
# What may stand between two messages of a turn, as outputs and session logs call it.
_BETWEEN = frozenset(
    {
        "processing_start",
        "tool_start",
        "subagent_start",
        "tool_call",
        "subagent_call",
        "user_input",
        "user_input_injected",
    }
)


class SpokenText:
    """What a creature says in a turn, with a paragraph between its messages.

    A message ends where a tool or a sub-agent is called, where somebody else speaks,
    and where the model answers again, unless it goes on with an answer that broke off.
    """

    def __init__(self) -> None:
        self.parts: list[str] = []
        self._spoke = False
        self._parted = False
        self._broke_off = False
        self._end = ""

    @property
    def text(self) -> str:
        return "".join(self.parts)

    def part(self) -> None:
        """End the message; what comes next is another one."""
        self._parted = True

    def note(self, kind: str, data: Mapping[str, Any] | None = None) -> None:
        """Take in an activity of the turn, or an event of its log, that is no text."""
        if kind in _BETWEEN:
            self.part()
        elif kind == "assistant_message":
            metadata = ((data or {}).get("message") or {}).get("metadata") or {}
            self._broke_off = "response_outcome" in metadata
        elif kind == "assistant_round_start":
            self._parted = self._parted or not self._broke_off
            self._broke_off = False

    def add(self, piece: str) -> str:
        """Append ``piece``; returns it the way it follows the words before it."""
        if self._parted and self._spoke:
            piece = piece.lstrip("\r\n")
            if not piece.strip():
                return ""
            ends = len(self._end) - len(self._end.rstrip("\n"))
            piece = "\n" * (_PARAGRAPH - ends) + piece
        if not piece:
            return ""
        if piece.strip():
            self._spoke, self._parted = True, False
        self.parts.append(piece)
        self._end = (self._end + piece)[-_PARAGRAPH:]
        return piece


__all__ = ["SpokenText"]
