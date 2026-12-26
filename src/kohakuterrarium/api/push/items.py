"""What a notification can be about, read from the list of open sessions.

The list is the one the pages show, so a question has the same id here, on every page
and in its notification. Pure functions.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from urllib.parse import quote

from kohakuterrarium.modules.output.widgets.question import summarize_question
from kohakuterrarium.studio.persistence.listed.waiting import noted_in
from kohakuterrarium.utils.wording.plain import plain_text

WAITS, ENDED, TOLD, GIVEN, WORKS = "waits", "ended", "told", "given", "works"
# Stands in ``Item.side`` for the word that a device has for it.
NOW = "{now}"
# Begins the row of an agent outside KT, and of a Gems.
OUTSIDE, GEMS = "symbiont:", "gem:"
# How a turn ends that its user stopped, which is no news to them.
STOPPED_BY_USER = "interrupted"
# How a turn ended that waits for the user since a restart of KT.
CUT_OFF, CRASHED, UNEXPECTED = "cut_off", "crashed", "unexpected"
_GOES_ON = ("running", "waiting")
# As long as a model may write after its question that it has asked.
ASKING_SECONDS = 60.0


@dataclass(frozen=True)
class Item:
    """A question or what a restart cut off (``waits``), the end of a turn that a person asked for (``ended``), the
    newest result of a Gems that nobody opened (``told``), or a copy that another account
    gave and the user has not seen (``given``), or a turn that a person asked for and that
    goes on (``works``).

    ``row`` is the id of its session in the list, ``scope`` the one a page opens it by,
    ``names`` all it is known by there and ``saved`` that of its file. ``how`` is the state the turn ended in, ``more``
    how many other results wait beside this one, or in how many other sessions the same
    restart cut something off, ``since`` the time from which a result
    may be told; 0 where the list does not say it, and ``at`` when a turn ended.
    ``place``: where a tap leads, as the page names its places, if not to the session.
    ``called``: the name to show for ``who``, if it is another one; ``side``: which of two
    compared generations of it asks. ``here``: whether its session runs in this server,
    and is not only read from its file. ``choices``: the options of a question that is
    answered without its card, None for every other item. ``asks``: the turn ended with a
    question that waits and tells of it.
    """

    id: str
    kind: str
    row: str
    scope: str
    names: tuple[str, ...]
    session: str
    who: str
    tool: str = ""
    text: str = ""
    how: str = ""
    more: int = 0
    since: float = 0.0
    at: float = 0.0
    here: bool = True
    saved: str = ""
    place: tuple[str, ...] = ()
    called: str = ""
    side: str = ""
    choices: list[dict[str, str]] | None = None
    asks: bool = False


@dataclass(frozen=True)
class Read:
    """One reading of the list: what waits and which turns ended, and the ids of the
    sessions. ``unclear`` ones may have questions that were not read; ``asked`` is when a
    person last asked each for something, and of a Gems its result that rang last."""

    items: dict[str, Item]
    rows: frozenset[str]
    unclear: frozenset[str]
    asked: dict[str, str]


def _name_of(row: dict[str, Any]) -> str:
    about = (plain_text(str(row.get(key) or "")) for key in ("summary", "preview"))
    named = (row.get("title"), *about, row.get("config_name"))
    return next((" ".join(str(name).split()) for name in named if name), "")


def _names(row: dict[str, Any]) -> tuple[str, ...]:
    names = [str(row[key]) for key in ("runtime_id", "saved_name") if row.get(key)]
    kept = row.get("kept_by") or {}
    if names and kept.get("kind") == "gem":
        # The page of a Gems shows its session.
        names.append(GEMS + kept["id"])
    return tuple(names)


def _called(row: dict[str, Any], who: str) -> str:
    """By which other name the user knows the creature ``who`` of a session."""
    return str((row.get("called") or {}).get(who) or "")


def _side(row: dict[str, Any]) -> str:
    """The generation that speaks in a session, ``{now}`` for the one the creature is now,
    and what the user had asked for; "" but in a comparison."""
    one = row.get("generation")
    if not one:
        return ""
    made = datetime.fromisoformat(one["at"]).astimezone().strftime("%H:%M")
    why = " ".join(str(one["why"]).split())
    return " · ".join(part for part in (NOW if one["now"] else made, why) if part)


def _questions(row: dict[str, Any]) -> Iterable[dict[str, Any]]:
    """What the page counts as waiting in a session, each once."""
    held = row.get("waiting") or ()
    yield from (ask for ask in row.get("asks") or () if ask.get("id"))
    for one in row.get("questions") or ():
        if not (one.get("wait") and one.get("creature") in held):
            yield one
    for drive in row.get("stopped_drives") or ():
        id = f"drive:{drive['drive_id']}@{drive['at']}"
        yield {"id": id, "creature": drive["creature"], "text": drive.get("title")}


def _how(one: dict[str, Any]) -> str:
    return next((how for how in (CRASHED, UNEXPECTED) if one.get(how)), CUT_OFF)


def _cut_off(row: dict[str, Any], names: tuple[str, ...]) -> Iterable[Item]:
    """What each restart cut off in a session and waits for the user."""
    for one in row.get("cut_off") or ():
        who = one["creatures"]
        yield Item(
            id=one["id"],
            kind=WAITS,
            row=str(row["id"]),
            scope=names[0],
            names=names,
            session=_name_of(row),
            who=", ".join(who),
            called=", ".join(_called(row, name) or name for name in who),
            how=_how(one),
            here=bool(row.get("is_live")),
            saved=str(row.get("saved_name") or ""),
        )


def waiting_in(saved: Iterable[dict[str, Any]]) -> frozenset[str]:
    """The ids of all that waits in the rows of the session index."""
    return frozenset(
        one["id"] for row in saved for one in (*_questions(row), *noted_in(row))
    )


def end_id(row: str, asked: str) -> str:
    """The id for the end of the turn that was asked for at that time."""
    return f"{ENDED}:{row}:{asked}"


def works_id(row: str, asked: str) -> str:
    """The id for that turn while it runs."""
    return f"{WORKS}:{row}:{asked}"


def _asked_turn(row: dict[str, Any], before: str) -> tuple[str, Item | None]:
    """When a person last asked a running session for something, "" for never, and the
    turn for it: that it runs, or how it ended, once the session rests.

    ``before`` is what was known of it: a creature that comes back after a restart of KT
    does not know who asked for the turn it goes on with.
    """
    turn, asked = row["turn"], row.get("asked_at") or before
    state = turn["state"]
    if not asked or state == "idle":
        return "", None
    runs = state == "running"
    goes_on = state in _GOES_ON or (state == STOPPED_BY_USER and turn.get("cut_off"))
    if not runs and (goes_on or (turn.get("ended_at") or "") < asked):
        return asked, None
    names, begun_or_ended = _names(row), asked if runs else turn["ended_at"]
    return asked, Item(
        id=(works_id if runs else end_id)(str(row["id"]), asked),
        kind=WORKS if runs else ENDED,
        row=str(row["id"]),
        scope=names[-1] if names[-1].startswith(GEMS) else names[0],
        names=names,
        session=_name_of(row),
        who=str(turn.get("creature") or ""),
        called=_called(row, str(turn.get("creature") or "")),
        side=_side(row),
        how=state,
        at=datetime.fromisoformat(begun_or_ended).timestamp(),
        saved=str(row.get("saved_name") or ""),
    )


def _ended_asking(row: dict[str, Any], turn: Item, asked: str) -> bool:
    """Whether the last that turn did was to put a question to the user, which waits."""
    since = max(datetime.fromisoformat(asked).timestamp(), turn.at - ASKING_SECONDS)
    return turn.kind == ENDED and any(
        one.get("creature") == turn.who and float(one.get("asked_at") or 0) >= since
        for one in _questions(row)
    )


def read_items(rows: list[dict[str, Any]], asked: dict[str, str]) -> Read:
    """Read the list; ``asked`` is that of the reading before."""
    items: dict[str, Item] = {}
    unclear, now = set(), {}
    for row in rows:
        row_id, names = str(row["id"]), _names(row)
        if not names:
            continue
        for one in _questions(row):
            items[one["id"]] = Item(
                id=one["id"],
                kind=WAITS,
                row=row_id,
                scope=names[0],
                names=names,
                session=_name_of(row),
                who=str(one.get("creature") or ""),
                called=_called(row, str(one.get("creature") or "")),
                side=_side(row),
                tool=str(one.get("tool") or ""),
                text=str(one.get("text") or ""),
                choices=one.get("choices"),
                at=float(one.get("asked_at") or 0),
                here=bool(row.get("is_live")),
                saved=str(row.get("saved_name") or ""),
            )
        for item in _cut_off(row, names):
            first = items.get(item.id)
            items[item.id] = replace(first, more=first.more + 1) if first else item
        if not row.get("is_live") or row.get("turn") is None:
            if row.get("is_live"):
                unclear.add(row_id)
            if row_id in asked:
                now[row_id] = asked[row_id]
            continue
        since, turn = _asked_turn(row, asked.get(row_id, ""))
        if since:
            now[row_id] = since
        if turn is not None:
            items[turn.id] = replace(turn, asks=_ended_asking(row, turn, since))
    ids = frozenset(str(row["id"]) for row in rows)
    return Read(items, ids, frozenset(unclear), now)


def outside_items(symbionts: list[dict[str, Any]]) -> dict[str, Item]:
    """What agents outside KT that manage it ask the user."""
    found = {}
    for one in symbionts:
        scope = OUTSIDE + one["id"]
        for entry in one.get("questions") or ():
            asked = summarize_question(entry["id"], entry.get("spec"))
            found[entry["id"]] = Item(
                id=entry["id"],
                kind=WAITS,
                row=scope,
                scope=scope,
                names=(scope,),
                session=str(one.get("name") or ""),
                who=str(one.get("name") or ""),
                tool=asked["tool"],
                text=asked["text"],
                choices=asked.get("choices"),
            )
    return found


def is_elsewhere(gem: dict[str, Any]) -> bool:
    """Whether another server has this Gems, so that its row does not tell its results."""
    return gem["state"] == "elsewhere"


def told_items(
    gems: list[dict[str, Any]], asked: dict[str, str]
) -> tuple[dict[str, Item], dict[str, str]]:
    """The unopened result of each Gems that rang last, and which one that is.

    One that rang before the one of ``asked`` is no news: the later one was opened.
    """
    found, times = {}, {}
    for one in gems:
        scope = GEMS + one["id"]
        if before := asked.get(scope):
            times[scope] = before
        if not (ringing := one.get("ringing")):
            continue
        newest = max(ringing, key=lambda result: result["ring_at"])
        since = newest["ring_at"]
        this = f"{since}:{newest['id']}"
        if before and this != before and since <= float(before.partition(":")[0]):
            continue
        times[scope] = this
        id = f"{TOLD}:{one['id']}:{newest['id']}:{newest['at']}"
        found[id] = Item(
            id=id,
            kind=TOLD,
            row=scope,
            scope=scope,
            names=(scope,),
            session=one["name"],
            who=one["name"],
            text=newest["text"],
            more=len(ringing) - 1,
            since=since,
        )
    return found, times


def _seconds(at: Any) -> float:
    try:
        return datetime.fromisoformat(at).timestamp()
    except (TypeError, ValueError):
        return 0.0


def given_items(given: list[dict[str, Any]]) -> dict[str, Item]:
    """The copies that the user was given and has not seen, from the list of an account.

    ``who`` gave it, ``session`` is its title and ``how`` its kind.
    """
    found = {}
    for one in given:
        if one.get("seen"):
            continue
        id, name = f"{GIVEN}:{one['id']}", str(one["session"])
        place = ("history", name)
        if one["kind"] == "pearl":
            names = (name, one["creature"], one["pearl"])
            place = ("pearl", *(quote(str(part), safe="") for part in names))
        found[id] = Item(
            id=id,
            kind=GIVEN,
            row=id,
            scope=name,
            names=(name,) if one["kind"] == "session" else (),
            session=str(one.get("title") or ""),
            who=str(one.get("by") or ""),
            how=str(one["kind"]),
            since=_seconds(one.get("at")),
            here=False,
            saved=name,
            place=place,
        )
    return found


__all__ = [
    "CRASHED",
    "CUT_OFF",
    "ENDED",
    "GEMS",
    "GIVEN",
    "NOW",
    "OUTSIDE",
    "STOPPED_BY_USER",
    "TOLD",
    "WAITS",
    "WORKS",
    "Item",
    "Read",
    "end_id",
    "given_items",
    "is_elsewhere",
    "outside_items",
    "read_items",
    "told_items",
    "waiting_in",
    "works_id",
]
