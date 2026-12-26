"""Whether a Drive goes on by itself, and if not, why it stopped.

A status only says what was last decided about a Drive: an ``active`` one whose budget
is used up has no next turn. :func:`stop_of` tells such a stop from the record, its
deliveries and the verdict of its registration; every surface shows the plain dict of
:meth:`Stop.to_dict`, and those without translations the sentence of :func:`stop_text`.
"""

import inspect
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import reduce
from typing import Any

from kohakuterrarium.core.budget import COST_REACHED
from kohakuterrarium.core.conversation.file_note import LIMIT_ABOVE
from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.terrarium.drive.models import (
    DriveDelivery,
    DriveProgress,
    DriveRecord,
    DriveStatus,
)

LIVE_DELIVERY_STATES = frozenset({"pending", "claimed", "admitted", "retry_wait"})
# As much of what a turn said last as one line has room for.
SAID_CHARS = 200
_MARKUP = re.compile(r"^(?:#+|[-*>]|\d+\.)\s+|\*\*|`")
_BUDGETS = {
    "turns": "stopped: {used} of {limit} runs used",
    "tool_calls": "stopped: {used} of {limit} tool calls used",
    "time": "stopped: {used} of {limit} minutes used",
}
# What KT itself writes as the reason of a block.
_CAUSES = {
    "delivery_dead_lettered": "its turns failed",
    "readiness_error": "it could not be determined whether it goes on",
    "verification rejected": "the user sent it back",
    "assignee_removed": "the creature that had it was removed",
    "reconcile_invalid_topology": "the creature that had it is not in this graph any more",
    "resume_unresolved_assignee": "the creature that had it did not come back",
    "user_interrupted": "you interrupted its turn",
}
_DELIVERIES = {
    "claimed": "on its way",
    "admitted": "delivered",
    "acknowledged": "done",
    "retry_wait": "retrying",
    "dead_letter": "undeliverable",
}
# With more of them than this, the first two are named and the rest counted.
_NAMED = 3
_WAITED = {
    "creature": "{name}",
    "subagent": "sub-agent {name}",
    "tool": "the tool {name}",
    "command": "a command",
    "machine": "another machine",
}
_REASONS = {"dependency_ready": "dependency ready", "manual_wake": "woken by hand"}


@dataclass(frozen=True)
class Stop:
    """Why a Drive does not go on by itself, since when, and what came of it.

    ``reason`` is a budget that is used up (``turns``, ``tool_calls``, ``time`` in
    seconds) with ``used`` and ``limit``, or ``blocked``, ``proposed`` (its end waits for
    the user), ``nobody`` (no creature has it), ``by_hand`` (one turn per wake),
    ``money`` or ``other``. ``asks`` is true when only a decision of the user gets it
    further that is asked nowhere else. ``money`` is the limit in dollars that holds its
    creature: ``limit``, ``used`` and ``more``, or ``limit`` and ``name`` of one above.
    """

    reason: str
    at: str
    used: float | None = None
    limit: float | None = None
    text: str = ""
    last: str = ""
    asks: bool = True
    money: dict[str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def last_line(text: str) -> str:
    """The last paragraph of what was said, as one line without markup."""
    parts = [part for part in re.split(r"\n\s*\n", text or "") if part.strip()]
    if not parts:
        return ""
    lines = (_MARKUP.sub("", line.strip()) for line in parts[-1].splitlines())
    line = " ".join(" ".join(lines).split())
    return line if len(line) <= SAID_CHARS else line[: SAID_CHARS - 1] + "…"


def ask_readiness(
    registration: Any,
    record: DriveRecord,
    deps: Mapping[str, DriveStatus],
    now: datetime,
    deliveries: Sequence[DriveDelivery],
) -> Any:
    """Call readiness with what the finished turns used, as far as it asks for it."""
    ended = [each for each in deliveries if each.state == "acknowledged"]
    used = {
        "turns_used": len(ended),
        "tool_calls_used": sum(each.tool_calls for each in ended),
        "walltime_s": sum(each.took_s for each in ended),
    }
    fn = registration.readiness
    return fn(record, deps, now, **_taken_by(fn, used))


def _taken_by(fn: Any, known: dict[str, Any]) -> dict[str, Any]:
    """What of ``known`` the callback ``fn`` has parameters for."""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return {}
    if any(p.kind is p.VAR_KEYWORD for p in params.values()):
        return known
    return {name: value for name, value in known.items() if name in params}


def stop_of(
    record: DriveRecord,
    deliveries: Sequence[DriveDelivery],
    progress: Sequence[DriveProgress],
    verdict: Any,
    *,
    assigned: bool,
    proposed: bool,
    held: StopTurn | None = None,
) -> Stop | None:
    """Why the Drive has no next turn, or None while it has one or was put to rest.

    ``held`` is the limit that lets its creature make no request.
    """
    if record.status not in (DriveStatus.ACTIVE, DriveStatus.BLOCKED):
        return None
    blocked = record.status is DriveStatus.BLOCKED
    under_way = any(d.state in LIVE_DELIVERY_STATES for d in deliveries)
    if not blocked and under_way and held is None:
        return None
    ended = [d for d in deliveries if d.acknowledged_at is not None]
    newest = max(ended, key=lambda d: d.acknowledged_at, default=None)
    change = record.status_change
    since = change.at if blocked and change else record.updated_at
    if not blocked and newest is not None:
        since = max(since, newest.acknowledged_at)
    known = {
        "at": since.isoformat(),
        "text": record.status_reason or "" if blocked else "",
        "last": _result(deliveries, newest, progress),
    }
    spent = getattr(verdict, "spent", None)
    if proposed:
        return Stop("proposed", **known)
    if spent is not None:
        return Stop(spent.what, used=spent.used, limit=spent.limit, **known)
    if blocked:
        by_user = change is not None and change.by.kind == "user"
        return Stop("blocked", asks=not by_user, **known)
    if not assigned:
        return Stop("nobody", asks=False, **known)
    if held is not None and (under_way or getattr(verdict, "re_arm", False)):
        return _at_limit(held, known)
    if verdict is None or getattr(verdict, "re_arm", False):
        return None
    if not any(d.lifecycle_epoch == record.lifecycle_epoch for d in ended):
        return None
    if getattr(verdict, "ready", False) or getattr(verdict, "initial", False):
        return Stop("by_hand", asks=False, **known)
    reason = str(getattr(verdict, "reason", None) or "")
    return Stop("other", asks=False, **{**known, "text": reason})


def _at_limit(held: StopTurn, known: dict[str, Any]) -> Stop:
    """The stop of a Drive whose creature ``held`` lets make no request."""
    above = held.note is not None and held.note.get("kind") == LIMIT_ABOVE
    if above or str(held.parts.get("code") or "").startswith(COST_REACHED):
        of = {"name": held.note["name"]} if above else {}
        money = {k: held.parts[k] for k in ("limit", "used", "more") if k in held.parts}
        return Stop("money", asks=False, money={**money, **of}, **known)
    return Stop("other", asks=False, **{**known, "text": held.reason})


def _result(
    deliveries: Sequence[DriveDelivery],
    newest: DriveDelivery | None,
    progress: Sequence[DriveProgress],
) -> str:
    """What its last turn said or failed with, else the last progress it reported."""
    failed = [d for d in deliveries if d.state == "dead_letter" and d.last_error]
    lost = max(failed, key=lambda d: d.created_at, default=None)
    if lost and (newest is None or lost.created_at > newest.created_at):
        return last_line(lost.last_error)
    note = max(progress, key=lambda p: p.created_at, default=None)
    if newest is not None and newest.said:
        return newest.said
    return last_line(note.summary) if note is not None else ""


def in_english(text: str, /, **values: Any) -> str:
    """A sentence as it is written here, filled in with ``values``."""
    return text.format(**values)


def cause_text(reason: str, say: Callable[..., str] = in_english) -> str:
    """The reason of a status: KT's own in words, that of a creature as it gave it."""
    return say(_CAUSES[reason]) if reason in _CAUSES else reason


def reason_text(delivery: DriveDelivery, say: Callable[..., str] = in_english) -> str:
    """Why the Drive got this turn, for example ``woken by hand``."""
    return say(_REASONS.get(delivery.reason, delivery.reason))


def delivery_text(delivery: DriveDelivery, say: Callable[..., str] = in_english) -> str:
    """What became of a turn and why the Drive got it."""
    state = say(_DELIVERIES.get(delivery.state, delivery.state))
    return f"{state} · {reason_text(delivery, say)}"


def stop_text(
    stop: Mapping[str, Any] | None, say: Callable[..., str] = in_english
) -> str:
    """Why a Drive stopped, for example ``stopped: 40 of 40 runs used``."""
    if not stop:
        return ""
    why = cause_text(stop["text"], say)
    match stop["reason"]:
        case "turns" | "tool_calls" | "time" as what:
            scale = 60 if what == "time" else 1
            used, limit = (f"{stop[key] / scale:.0f}" for key in ("used", "limit"))
            return say(_BUDGETS[what], used=used, limit=limit)
        case "money" if name := stop["money"].get("name"):
            text = "stopped: the money limit of ${limit} of {name} is reached"
            return say(text, limit=stop["money"]["limit"], name=name)
        case "money":
            text = "stopped: the money limit of ${limit} is reached, ${used} used"
            return say(text, limit=stop["money"]["limit"], used=stop["money"]["used"])
        case "blocked":
            return say("blocked: {why}", why=why) if why else say("blocked")
        case "proposed":
            return say("says it is done: approve it or let it go on")
        case "nobody":
            return say("stopped: no creature has it")
        case "by_hand":
            return say("waits until you let it go on")
    return say("does not go on now: {why}", why=why)


def standing_word(row: Mapping[str, Any]) -> str:
    """The status of a Drive row, or ``stopped``, ``waits`` or ``resting`` for an active
    one that has no turn now."""
    if row["status"] != "active":
        return str(row["status"])
    if row.get("stopped"):
        return "stopped"
    if row.get("waits_for"):
        return "waits"
    return "resting" if row.get("goes_on_at") else "active"


def standing_text(row: Mapping[str, Any], say: Callable[..., str] = in_english) -> str:
    """How a Drive row stands, for example ``waits for scout and writer``."""
    word = standing_word(row)
    if word != "waits":
        return say(word)
    return say("waits for {what}", what=_listed(_waited(row["waits_for"], say), say))


def _waited(given: Sequence[Mapping[str, Any]], say: Callable[..., str]) -> list[str]:
    """What is waited for, each once, and all commands as one."""
    commands = sum(one["kind"] == "command" for one in given)
    named = {**_WAITED, "command": "{n} commands"} if commands > 1 else _WAITED
    said = (
        say(named.get(one["kind"], "{name}"), name=one["name"], n=commands)
        for one in given
    )
    return list(dict.fromkeys(said))


def _listed(names: list[str], say: Callable[..., str]) -> str:
    """``a, b and c``, or ``a, b and 3 more``."""
    if len(names) == 1:
        return names[0]
    cut = len(names) > _NAMED
    first = names[: 2 if cut else -1]
    some = reduce(lambda so_far, one: say("{some}, {one}", some=so_far, one=one), first)
    if cut:
        return say("{some} and {n} more", some=some, n=len(names) - len(first))
    return say("{some} and {last}", some=some, last=names[-1])


__all__ = [
    "Stop",
    "ask_readiness",
    "cause_text",
    "delivery_text",
    "last_line",
    "reason_text",
    "standing_text",
    "standing_word",
    "stop_of",
    "stop_text",
]
