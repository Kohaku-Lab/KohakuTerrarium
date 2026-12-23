"""Why a Gem wakes up and why a wake did not finish, in words and as kinds."""

from kohakuterrarium.llm.deferred_provider import NO_USABLE_MODEL
from kohakuterrarium.studio.gems.rhythm import plan

ASKED = "the user woke you"
NEWS = "something happened, see below"
LETTER = "a creature wrote to you, see below"
WROTE = "a creature wrote to you meanwhile"
# Not a reason to wake: what the diary says of a turn that was no wake.
TALKED = "in a conversation"

CUT = "KT stopped in the middle of it"
TOO_LONG = "it took too long and was stopped"
OUTSIDE = "its turn was stopped from outside"

# What the words are about, for a client that says it in its own words.
_WHY = {
    plan.FIRST: "first",
    plan.MORNING: "morning",
    plan.LOOK: "look",
    plan.EVENING: "evening",
    plan.WEEK: "week",
    plan.FLOOR: "day",
    plan.RETRY: "again",
    plan.STEADY: "list",
    plan.GIVEN: "given",
    ASKED: "asked",
    NEWS: "news",
    LETTER: "letter",
    WROTE: "letter",
    TALKED: "talk",
}
_TROUBLE = {CUT: "cut", TOO_LONG: "long", OUTSIDE: "outside"}


def why(reason: str) -> dict[str, str]:
    """A reason to wake as its ``kind`` and, where it has some, its own ``text``."""
    if reason in _WHY:
        return {"kind": _WHY[reason], "text": ""}
    if reason.startswith(plan.CHOSEN):
        text = reason.removeprefix(plan.CHOSEN)
        return {"kind": "chosen", "text": "" if text == plan.NO_REASON else text}
    _item, due, what = reason.partition(plan.DUE)
    return {"kind": "item", "text": what} if due else {"kind": "other", "text": reason}


def trouble(error: str) -> dict[str, str] | None:
    """What kept a wake from its end, as ``kind`` and ``text`` like :func:`why`."""
    if not error:
        return None
    kind = _TROUBLE.get(error, "other")
    if error.startswith(NO_USABLE_MODEL):
        kind = "model"
    return {"kind": kind, "text": error if kind == "other" else ""}


__all__ = [
    "ASKED",
    "CUT",
    "LETTER",
    "NEWS",
    "OUTSIDE",
    "TALKED",
    "TOO_LONG",
    "WROTE",
    "trouble",
    "why",
]
