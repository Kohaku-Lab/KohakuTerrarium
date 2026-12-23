"""What was said between a creature and its user, read from the events of a session."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.builtins.kt_ui.markup_lex import split_message

SHOWN_IN_KT = "[shown in KT]"


@dataclass(frozen=True)
class Said:
    """Words of the user or the creature; ``key`` is the ``pending_id`` they came with."""

    event: int
    text: str
    by_user: bool = False
    key: str = ""
    # More follows in the same turn.
    quiet: bool = False


@dataclass(frozen=True)
class TurnOver:
    """A turn has ended; without an answer it has ``failed`` or was ``stopped``."""

    event: int
    failed: bool = False
    stopped: bool = False


class Conversation:
    """Reads events in order and keeps what belongs to user and creature.

    Turns that a trigger opens are the creature's own; what it says in them counts
    from the moment the user joins in. One object reads a session on, call by call.
    """

    def __init__(self, to_user: bool = False) -> None:
        self.to_user = to_user
        # Where another object can go on: the end of the last whole turn.
        self.settled: dict[str, Any] = {}
        self._words: list[str] = []
        self._calls = False
        self._error = self._stop = False
        self._answered = False

    def read(self, events: Iterable[dict[str, Any]]) -> list[Said | TurnOver]:
        """What the next events of the session say."""
        found: list[Said | TurnOver] = []
        for event in events:
            number = int(event.get("event_id") or 0)
            match event.get("type"):
                case "user_input" | "user_input_injected":
                    self.to_user, self._answered = True, False
                    key = str(event.get("pending_id") or "")
                    text = user_words(event.get("content"))
                    found.append(Said(number, text, by_user=True, key=key))
                case "trigger_fired":
                    self.to_user = False
                case "assistant_round_start":
                    self._words, self._calls = [], False
                case "text_chunk":
                    self._words.append(str(event.get("content") or ""))
                case "tool_call" | "subagent_call":
                    self._calls = True
                case "assistant_message":
                    text = shown_text("".join(self._words))
                    self._words = []
                    self._answered = not self._calls
                    if self.to_user and text:
                        found.append(Said(number, text, quiet=self._calls))
                case "processing_error":
                    self._error = True
                case "activity:interrupt":
                    self._stop = True
                case "processing_end":
                    stopped = self._stop and not self._answered
                    failed = self._error and not self._answered and not stopped
                    found.append(TurnOver(number, failed, stopped))
                    self._words, self._answered = [], False
                    self._error = self._stop = False
                    self.settled = {
                        "event": number,
                        "ts": event.get("ts") or 0,
                        "to_user": self.to_user,
                    }
        return found


def user_words(content: Any) -> str:
    """The text of a user message, with the names of what is attached."""
    if not isinstance(content, list):
        return str(content or "").strip()
    lines = []
    for part in content:
        if not isinstance(part, dict):
            continue
        match part.get("type"):
            case "text":
                lines.append(str(part.get("text") or ""))
            case "file":
                name = (part.get("file") or {}).get("name") or "file"
                lines.append(f"[file: {name}]")
            case "image_url":
                name = (part.get("meta") or {}).get("source_name") or "picture"
                lines.append(f"[picture: {name}]")
    return "\n".join(line for line in lines if line.strip()).strip()


def shown_text(text: str) -> str:
    """The text of an answer without the blocks that only KT can draw."""
    parts = (
        segment["text"] if segment["kind"] == "markdown" else SHOWN_IN_KT
        for segment in split_message(text)
    )
    return "\n".join(part.strip("\n") for part in parts if part.strip()).strip()


__all__ = ["Conversation", "Said", "TurnOver", "shown_text", "user_words"]
