"""Who reads what a creature answers in the turn that runs.

Words of a place where others read along bring that with their way (:data:`ALONG`), under
:data:`OTHERS`: ``{"asked": names, "user": whether the user is one of them}``. It holds for
the whole turn, and for the turns that the results of its jobs open.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.incoming.ways import ALONG

OTHERS = "others"
# Said in both cases.
_PRIVATE = (
    "What is about health, money, leaving or looking for a job, love, quarrels or other "
    "people stays out, its title too"
)
_TO_USER = (
    "[This is for you. Your user asks at {at}, and everybody there reads what you send. "
    + _PRIVATE
    + ', unless they have said it there themselves: write "the rest I tell you in KT".]'
)
_TO_OTHERS = (
    "[This is for you. {who} at {at}, and everybody there reads what you send. Your user "
    "has told this to you, not to them: send what your user shows or would say there. "
    + _PRIVATE
    + ": for the rest they can ask your user.]"
)
_IF_SENT = (
    "[This is for you. If you write of this to {at}, everybody there reads it: send what "
    "your user shows or would say there. "
    + _PRIVATE
    + ", unless your user names it for them: tell your user what you left out. To your "
    "user alone you say all of it.]"
)
# So many places are named.
_NAMED = 5


def note_readers(
    agent: Any, events: Iterable[TriggerEvent], *, opens: bool = False
) -> None:
    """Remember the places that ``events`` come from; ``opens``: they begin a turn."""
    events = list(events)
    goes_on = not opens or all(e.type == EventType.TOOL_COMPLETE for e in events)
    places = dict(agent.read_along) if goes_on else {}
    agent.told_open_places = agent.told_open_places and goes_on
    for event in events:
        for way in (event.context or {}).get(ALONG) or ():
            if (others := way.get(OTHERS)) is not None:
                asked = [*places.get(way["name"], ()), others]
                places[way["name"]] = asked
    agent.read_along = places


def who_reads(agent: Any) -> str:
    """What stands below private words that a tool gives ``agent`` in this turn; "" when
    nobody but the user can read of it.

    Where the user alone reads the answer it names the places with other readers to which
    the creature can write, once in a turn.
    """
    places = agent.read_along
    if not places:
        return _if_sent(agent)
    at, asked = ", ".join(places), [one for all_ in places.values() for one in all_]
    names = list(dict.fromkeys(name for one in asked for name in one["asked"]))
    if names and all(one["user"] for one in asked if one["asked"]):
        return _TO_USER.format(at=at)
    who = f"{', '.join(names)} asked" if names else "Others write"
    return _TO_OTHERS.format(who=who, at=at)


def _if_sent(agent: Any) -> str:
    at = agent.open_places() if agent.open_places is not None else []
    if not at or agent.told_open_places:
        return ""
    agent.told_open_places = True
    more = ["every other chat place"] if len(at) > _NAMED else []
    return _IF_SENT.format(at=" or ".join([*at[:_NAMED], *more]))


__all__ = ["OTHERS", "note_readers", "who_reads"]
