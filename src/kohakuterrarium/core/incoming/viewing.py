"""What the user has before them on the page, as a creature is told of it.

A client sends it with a message: ``{"path", "machine", "lines", "text", "unsaved"}``
for the file open beside the chat, with the marked lines and what stands in them, or
none of these when no file is open. A creature hears of it once, and again when the file
or the lines are others or its context no longer holds it.

``window`` is what the message's own window can show in another way:
``{"page", "message", "can": {name: [value, ...]}}``. A creature that has the tool for it
hears of ``can`` in the same way.
"""

import re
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
# The same of the window, inside ``viewing``.
WINDOW = "window"
# The tool that changes what a window shows.
ADJUST_VIEW = "adjust_view"
_KEY = "open"
_MAX_TEXT = 2000
_MAX_NAMES = 16
_MAX_VALUES = 24
_VIEW_WORD = re.compile(r"[a-z][a-z_]{0,31}")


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
    known = _told(agent, VIEWING)
    before = known.meta if known is not None else {}
    _note(agent, VIEWING, now, before, lambda: viewing_text(said, before))
    can = _window_can(said)
    if can and agent.offers_tool(ADJUST_VIEW):
        known = _told(agent, WINDOW)
        before = known.meta.get("can") if known is not None else None
        _note(agent, WINDOW, {"can": can}, {"can": before}, lambda: window_text(can))


def _note(agent: Any, source: str, now: dict, before: dict, text: Any) -> None:
    """Tell ``text()`` of ``source`` when ``now`` is not what was told ``before``."""
    if now != before:
        _tell(agent, source, text(), now)
        agent.context_lost.discard(source)
    elif (waiting := agent.waiting_slip(source, _KEY)) is not None:
        agent.withdraw_slip(waiting.id)


def _told(agent: Any, source: str) -> Slip | None:
    """The newest slip of ``source`` that the creature's context still holds."""
    if source in agent.context_lost:
        return None
    return _newest(agent.controller.conversation.get_messages(), source)


def carry_viewing(agent: Any, messages: Iterable[Any]) -> None:
    """Tell ``agent`` again what it was told with ``messages``, which are replaced."""
    replaced = list(messages)
    for source in (VIEWING, WINDOW):
        if (slip := _newest(replaced, source)) is not None:
            _tell(agent, source, slip.text, slip.meta)


def _newest(messages: list[Any], source: str) -> Slip | None:
    return next(
        (
            slip
            for message in reversed(messages)
            for slip in reversed(placed_slips(message.metadata))
            if slip.source == source
        ),
        None,
    )


def _tell(agent: Any, source: str, text: str, meta: dict[str, Any]) -> None:
    agent.add_slip(text, source=source, key=_KEY, meta=meta)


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


# ── what a window can show in another way ────────────────────────────


def _window_can(said: dict[str, Any]) -> dict[str, list[str]]:
    window = said.get(WINDOW)
    return can_change(window.get("can")) if isinstance(window, dict) else {}


def window_of(event: TriggerEvent) -> dict[str, Any] | None:
    """The window ``event`` was written in, when something in it can be changed."""
    viewing = (event.context or {}).get(VIEWING)
    if not isinstance(viewing, dict) or not _window_can(viewing):
        return None
    window = viewing[WINDOW]
    page, message = window.get("page"), window.get("message")
    if not isinstance(page, str) or not page or not isinstance(message, int):
        return None
    return {"page": page[:64], "message": message}


def view_word(value: Any) -> str:
    """A name or value of a page's vocabulary; empty for anything else."""
    good = isinstance(value, str) and _VIEW_WORD.fullmatch(value)
    return value if good else ""


def can_change(value: Any) -> dict[str, list[str]]:
    """What a client says can be changed, by name, with the values each may have."""
    pairs = list(value.items())[:_MAX_NAMES] if isinstance(value, dict) else ()
    found = {
        name: [one for one in map(view_word, values[:_MAX_VALUES]) if one]
        for name, values in pairs
        if view_word(name) and isinstance(values, list)
    }
    return {name: values for name, values in found.items() if values}


def changes_said(can: dict[str, list[str]]) -> str:
    """``can`` in words: ``tab: chat, graph; panel: none, usage``."""
    return "; ".join(f"{name}: {', '.join(values)}" for name, values in can.items())


def window_text(can: dict[str, list[str]]) -> str:
    """What the creature reads about the window its user writes in."""
    return (
        f"[{ADJUST_VIEW} can change what the page shows in which the user writes. "
        f"{changes_said(can)}.]"
    )


__all__ = [
    "ADJUST_VIEW",
    "VIEWING",
    "WINDOW",
    "can_change",
    "carry_viewing",
    "changes_said",
    "note_viewing",
    "view_word",
    "viewing_text",
    "window_of",
    "window_text",
]
