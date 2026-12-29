"""Why a Gem wakes up and why a wake did not finish, in words and as kinds."""

import re
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.llm.deferred_provider import NO_USABLE_MODEL
from kohakuterrarium.studio.gems.rhythm import plan
from kohakuterrarium.studio.manage.look import cut
from kohakuterrarium.utils.refusal import told_apart

ASKED = "the user woke you"
CHAT = "somebody wrote to you in a chat, see below"
ROOM = "your user calls you into a chat room, see below"
LETTER = "a creature wrote to you, see below"
WROTE = "a creature wrote to you meanwhile"
# The kind of news that tells it who asked in a group and has seen no answer.
UNANSWERED = "unanswered"
# Reasons for which it looks at all of KT, also when there is news.
OF_ITS_DAY = frozenset(
    {plan.FIRST, plan.MORNING, plan.LOOK, plan.EVENING, plan.WEEK, plan.FLOOR, ASKED}
)
# What became of a session, followed by the names of the sessions it became.
_SESSIONS = {
    "ended": "a session has finished: ",
    "failed": "a session has failed: ",
    "asks": "a session asks something: ",
}
_HAPPENED = re.compile(
    rf'{plan.HAPPENED}(charging|unplugged|tag|arrived|left)(?: "(.+?)")? at \d{{4}}-'
)
_ALSO = {"gone": "failed", "cut_off": "failed"}
NAMED = 3
NAME_CHARS = 60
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
    CHAT: "chat",
    ROOM: "room",
    LETTER: "letter",
    WROTE: "letter",
    TALKED: "talk",
    # As KohakuTerrarium 3.0.0 wrote them into the diary.
    "your first wake-up": "first",
    "morning: plan your day": "morning",
    "time to look around": "look",
    "evening: close your day": "evening",
    "end of the week: look back at it": "week",
    "your list has open entries": "list",
    "the user put something new on your list": "given",
}
_TROUBLE = {CUT: "cut", TOO_LONG: "long", OUTSIDE: "outside"}
# What the service of a model refused, by the kinds of ``utils.refusal``.
_REFUSED = {
    "key": "key",
    "sign_in": "key",
    "expired": "key",
    "program": "program",
    "credit": "credit",
    "limit": "limit",
    "busy": "limit",
    "away": "away",
    "model": "unavailable",
    "region": "unavailable",
    "address": "address",
    "context": "context",
    "content": "content",
}
_CODE = re.compile(r"Error code: (\d{3})")
_LIMIT = ("rate limit", "rate_limit", "usage limit", "usage_limit", "quota")
_AWAY = ("connect", "timed out", "timeout", "reachable", "overloaded")


def is_letter(entry: dict[str, Any]) -> bool:
    """Whether a creature wrote it to the Gem; words of a chat group are none."""
    return entry["kind"] == "message" and not entry.get("place")


def _written(entry: dict[str, Any]) -> str:
    if entry.get("by_user"):
        return ROOM
    return LETTER if is_letter(entry) else CHAT


def heard(news: Iterable[dict[str, Any]]) -> list[str]:
    """The reasons that ``news`` gives: who wrote, and what became of which sessions."""
    news = list(news)
    written = {
        _written(entry) for entry in news if entry["kind"] in ("message", UNANSWERED)
    }
    reasons = [text for text in (ROOM, LETTER, CHAT) if text in written]
    kinds = [_ALSO.get(entry["kind"], entry["kind"]) for entry in news]
    for kind, words in _SESSIONS.items():
        entries = [one for one, its in zip(news, kinds, strict=True) if its == kind]
        about = [entry["title"] or entry["session"] for entry in entries]
        names = list(dict.fromkeys(cut(name, NAME_CHARS) for name in about))
        if names:
            more = f" +{len(names) - NAMED}" if len(names) > NAMED else ""
            reasons.append(words + ", ".join(names[:NAMED]) + more)
    return reasons


def why(reason: str) -> dict[str, str]:
    """A reason to wake as its ``kind`` and, where it has some, its own ``text``."""
    if reason in _WHY:
        return {"kind": _WHY[reason], "text": ""}
    if reason.startswith(plan.CHOSEN):
        text = reason.removeprefix(plan.CHOSEN)
        return {"kind": "chosen", "text": "" if text == plan.NO_REASON else text}
    for kind, words in _SESSIONS.items():
        if reason.startswith(words):
            return {"kind": kind, "text": reason.removeprefix(words)}
    _item, due, what = reason.partition(plan.DUE)
    if due:
        return {"kind": "item", "text": what}
    if happened := _HAPPENED.match(reason):
        return {"kind": happened[1], "text": happened[2] or ""}
    return {"kind": "other", "text": reason}


def trouble(error: str) -> dict[str, str] | None:
    """What kept a wake from its end, as ``kind`` and, of an error, its own ``text``."""
    if not error:
        return None
    if error in _TROUBLE:
        return {"kind": _TROUBLE[error], "text": ""}
    if error.startswith(NO_USABLE_MODEL):
        return {"kind": "model", "text": ""}
    if found := told_apart(error):
        refusal = found[0]
        if refusal.kind in _REFUSED:
            text = refusal.said or found[1]
            return {"kind": _REFUSED[refusal.kind], "text": text}
        return {"kind": "other", "text": error}
    return {"kind": _kind_of(error), "text": error}


def _kind_of(error: str) -> str:
    """Whether the model is away, at its limit or refuses the login, else ``other``."""
    said, found = error.lower(), _CODE.search(error)
    code = int(found[1]) if found else 0
    if code in (401, 403):
        return "key"
    if code == 429 or any(word in said for word in _LIMIT):
        return "limit"
    if code >= 500 or not code and any(word in said for word in _AWAY):
        return "away"
    return "other"


__all__ = [
    "ASKED",
    "CHAT",
    "CUT",
    "LETTER",
    "OF_ITS_DAY",
    "OUTSIDE",
    "ROOM",
    "TALKED",
    "TOO_LONG",
    "UNANSWERED",
    "WROTE",
    "heard",
    "is_letter",
    "trouble",
    "why",
]
