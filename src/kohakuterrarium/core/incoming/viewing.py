"""What the user has open beside the chat, as a creature is told of it.

A client sends it with a message: ``{"path", "machine", "lines", "text", "unsaved"}``
for an open file, with the marked lines and what stands in them, or an empty object
when no file is open. A creature hears of it once, and again when the file or the
lines are others or its context no longer holds it.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.incoming.pointing import (
    line_range,
    lines_said,
    path_said,
    points_at_lines,
    quoted_lines,
)
from kohakuterrarium.core.slips.model import Slip

# The key of an event's context that holds it, and the source of its slips.
VIEWING = "viewing"
_KEY = "open"
_MAX_TEXT = 2000


def note_viewing(agent: Any, events: Iterable[TriggerEvent]) -> None:
    """Let ``agent`` read what the newest of ``events`` says is open, if it is news."""
    said, content = None, None
    for event in events:
        found = (event.context or {}).get(VIEWING)
        if isinstance(found, dict):
            said, content = found, event.content
    if said is None:
        return
    now = _place(said)
    if "lines" in now and points_at_lines(
        content, now["path"], now.get("machine", ""), now["lines"]
    ):
        # The message itself quotes them.
        said = {**said, "text": ""}
    known = None if VIEWING in agent.context_lost else told_viewing(agent)
    if (known.meta if known is not None else {}) != now:
        _tell(agent, viewing_text(said, known.meta if known is not None else {}), now)
        agent.context_lost.discard(VIEWING)
    elif (waiting := agent.waiting_slip(VIEWING, _KEY)) is not None:
        agent.withdraw_slip(waiting.id)


def told_viewing(agent: Any) -> Slip | None:
    """The newest slip about it that the creature's context still holds."""
    return _newest(agent.controller.conversation.get_messages())


def carry_viewing(agent: Any, messages: Iterable[Any]) -> None:
    """Tell ``agent`` again what it was told with ``messages``, which are replaced."""
    if (slip := _newest(list(messages))) is not None:
        _tell(agent, slip.text, slip.meta)


def _newest(messages: list[Any]) -> Slip | None:
    return next(
        (
            slip
            for message in reversed(messages)
            for slip in reversed(placed_slips(message.metadata))
            if slip.source == VIEWING
        ),
        None,
    )


def _tell(agent: Any, text: str, place: dict[str, Any]) -> None:
    agent.add_slip(text, source=VIEWING, key=_KEY, meta=place)


def _place(said: dict[str, Any]) -> dict[str, Any]:
    """The file and lines ``said`` names; empty when no file is open."""
    if not (path := path_said(said.get("path"))):
        return {}
    place: dict[str, Any] = {"path": path}
    if machine := path_said(said.get("machine")):
        place["machine"] = machine
    if lines := line_range(said.get("lines")):
        place["lines"] = list(lines)
    return place


def viewing_text(said: dict[str, Any], before: dict[str, Any]) -> str:
    """What the creature reads about ``said`` when it knows of ``before``."""
    place = _place(said)
    if not place:
        return "[The user has no file open beside the chat any more.]"
    where = f" on the machine {place['machine']}" if "machine" in place else ""
    text = f"[Beside the chat the user has {place['path']}{where} open"
    lines = line_range(place.get("lines"))
    if lines is None:
        same = {**before, "lines": None} == {**place, "lines": None}
        return text + (", with no lines marked any more.]" if same else ".]")
    text += f" and has marked {lines_said(lines)}"
    if said.get("unsaved"):
        text += ", with changes that are not saved to the file"
    quote = quoted_lines(said.get("text"), "marked_lines", _MAX_TEXT)
    return f"{text}:]\n{quote}" if quote else f"{text}.]"


__all__ = ["VIEWING", "carry_viewing", "note_viewing", "told_viewing", "viewing_text"]
