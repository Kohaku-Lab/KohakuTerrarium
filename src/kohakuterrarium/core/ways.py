"""By which way a message came, as a creature is told of it.

An event of the user holds its way under :data:`WAY`: ``{"name", "says", "by"}``. The
page, the page on a phone and the terminal are one way, :data:`KT`, and ``by`` says
which. An event that brings words of others lists their ways under :data:`ALONG`.
``says`` holds, by a key, what the creature has to know of a way, its own name first. A
creature reads each of them once and only the name when the way changes. It reads all of
it again when its context no longer holds it, and a way whose ``as`` is another one now.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.slips.model import Slip

# The keys of an event's context; the first is also the source of the slips.
WAY = "way"
ALONG = "ways"
KT = "KT"
# What a client of KT calls itself in ``by``.
SIDES = frozenset({"page", "phone", "ktui"})


def note_ways(agent: Any, events: Iterable[TriggerEvent]) -> None:
    """Let ``agent`` read what is new to it about the ways of ``events``."""
    told, now = told_ways(agent)
    lines: list[str] = []
    said: dict[str, str] = {}
    written = False

    def say(way: dict[str, Any]) -> bool:
        """Say what is not known of ``way``; whether that names it."""
        known, name = told | said, way["name"]
        news = []
        for key, text in (way.get("says") or {}).items():
            what = way.get("as", "") if key == name else ""
            if known.get(key) != what:
                news.append(key)
                lines.append(text)
                said[key] = what
        return name in news

    for event in events:
        context = event.context or {}
        for way in context.get(ALONG) or ():
            say(way)
        if event.type != EventType.USER_INPUT or context.get("rerun"):
            continue
        way = context.get(WAY) or {"name": KT}
        if not say(way) and way["name"] != now:
            lines.append(f"[{way['name']}]")
        now, written = way["name"], True
    if lines:
        anew = WAY in agent.context_lost
        _tell(agent, "\n".join(lines), {"known": said, "now": now, "anew": anew})
        agent.context_lost.discard(WAY)
    elif written and (waiting := agent.waiting_slip(WAY, WAY)) is not None:
        agent.withdraw_slip(waiting.id)


def told_ways(agent: Any) -> tuple[dict[str, str], str]:
    """What the context of ``agent`` still says of ways, and the user's last one."""
    if WAY in agent.context_lost:
        return {}, KT
    told: dict[str, str] = {}
    now = KT
    for slip in _slips(agent.controller.conversation.get_messages()):
        now = slip.meta["now"]
        told = ({} if slip.meta["anew"] else told) | slip.meta.get("known", {})
    return told, now


def carry_ways(agent: Any, messages: Iterable[Any]) -> None:
    """Tell ``agent`` again what it was told with ``messages``, which are replaced."""
    for slip in _slips(messages)[-1:]:
        _tell(agent, slip.text, slip.meta)


def way_said(event: TriggerEvent) -> str:
    """The way of a message for its record: its name, or which side of KT it was."""
    way = (event.context or {}).get(WAY)
    return str(way.get("by") or way["name"]) if isinstance(way, dict) else ""


def _slips(messages: Iterable[Any]) -> list[Slip]:
    return [
        slip
        for message in messages
        for slip in placed_slips(message.metadata)
        if slip.source == WAY
    ]


def _tell(agent: Any, text: str, known: dict[str, Any]) -> None:
    agent.add_slip(text, source=WAY, key=WAY, meta=known)


__all__ = [
    "ALONG",
    "KT",
    "SIDES",
    "WAY",
    "carry_ways",
    "note_ways",
    "told_ways",
    "way_said",
]
