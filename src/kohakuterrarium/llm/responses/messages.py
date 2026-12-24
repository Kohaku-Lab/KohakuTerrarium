"""The messages of one Responses answer: a progress update, then the result."""

from typing import Any

from kohakuterrarium.llm.openai.sanitize import strip_surrogates
from kohakuterrarium.llm.responses.wire import event_field

# On an assistant message: the phase and the length of each message in its text.
MESSAGE_PHASES = "_kt_message_phases"
_BETWEEN = "\n\n"
_PHASE_HOSTS = ("api.openai.com", "openai.azure.com")


def host_takes_phases(base_url: Any) -> bool:
    """Whether the endpoint knows ``phase`` on an assistant message it is sent."""
    return any(host in str(base_url or "").lower() for host in _PHASE_HOSTS)


class ResponsesMessages:
    """Join the messages of one answer into a text that can be parted again."""

    def __init__(self) -> None:
        self._phases: dict[Any, str] = {}
        self._parts: list[dict[str, Any]] = []
        self._current: Any = None

    def consume(self, event: Any) -> None:
        """Note the phase of a message when it begins or ends."""
        if event_field(event, "type") not in (
            "response.output_item.added",
            "response.output_item.done",
        ):
            return
        item = event_field(event, "item")
        phase = event_field(item, "phase")
        if event_field(item, "type") == "message" and isinstance(phase, str) and phase:
            self._phases[self._place(event, event_field(item, "id"))] = phase

    def read(self, event: Any) -> str:
        """The text of a delta; the first of a later message starts a paragraph."""
        delta = event_field(event, "delta")
        piece = strip_surrogates(delta) if isinstance(delta, str) else ""
        if not piece:
            return ""
        place = self._place(event, event_field(event, "item_id"))
        before = ""
        if not self._parts or place != self._current:
            before = _BETWEEN if self._parts else ""
            self._current = place
            self._parts.append({"place": place, "chars": 0})
        self._parts[-1]["chars"] += len(piece)
        return before + piece

    def phases(self) -> list[dict[str, Any]]:
        """What :func:`part_messages` needs; empty when no phase was given."""
        parts = [
            {"phase": self._phases.get(part["place"]), "chars": part["chars"]}
            for part in self._parts
        ]
        return parts if any(part["phase"] for part in parts) else []

    @staticmethod
    def _place(event: Any, item_id: Any) -> Any:
        index = event_field(event, "output_index")
        return index if isinstance(index, int) else item_id


def part_messages(text: str, phases: Any) -> list[tuple[str | None, str]]:
    """``text`` as the messages it was joined from, each with its phase.

    A text that was changed since stays whole, with the phase of its last message.
    """
    marks = [mark for mark in phases or [] if isinstance(mark, dict)]
    if not marks:
        return [(None, text)]
    parts, at = [], 0
    for mark in marks:
        if at and text[at : at + len(_BETWEEN)] != _BETWEEN:
            break
        at += len(_BETWEEN) if at else 0
        chars = mark.get("chars")
        end = at + (chars if isinstance(chars, int) else 0)
        parts.append((mark.get("phase"), text[at:end]))
        at = end
    if at != len(text) or len(parts) != len(marks):
        return [(marks[-1].get("phase"), text)]
    return parts
