"""Team notes as they are saved, sent to other machines and joined."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.core.memory.ids import split_id
from kohakuterrarium.core.memory.model import MAX_NAME_CHARS, TEAM, NoteChange

# How many earlier changes of a note are remembered to tell a newer text from another.
MAX_AFTER = 64


@dataclass(frozen=True, slots=True)
class TeamRecord:
    """The newest change of one note, also a deletion, and the changes it came after."""

    change: NoteChange
    after: tuple[str, ...] = ()

    def followed_by(self, change: NoteChange) -> "TeamRecord":
        return TeamRecord(change, _joined((self.change.id,), self.after))

    def to_row(self) -> dict[str, Any]:
        """The record as plain data."""
        row = self.change.payload()
        return {**row, "ts": self.change.at, "after": list(self.after)}

    @classmethod
    def from_row(cls, row: Any) -> "TeamRecord | None":
        """The record in ``row``, or None when it is unreadable."""
        change = NoteChange.from_event(row) if isinstance(row, Mapping) else None
        if change is None or split_id(change.id)[0] != TEAM:
            return None
        after = tuple(str(one) for one in row.get("after") or ())
        if change.follows:
            after = _joined((change.follows,), after)
        return cls(replace(change, where=TEAM, pair=None), after)


Records = dict[str, TeamRecord]


def join_records(
    mine: Mapping[str, TeamRecord], theirs: Iterable[TeamRecord]
) -> Records:
    """All notes of two teams that become one, the same whichever side joins.

    A text written after another replaces it. Of two texts that do not know each
    other the later one gets a name of its own, such as ``plan-2``.
    """
    joined = dict(mine)
    homeless: list[TeamRecord] = []
    for other in sorted(theirs, key=_age):
        own = joined.get(other.change.name)
        if own is None:
            joined[other.change.name] = other
            continue
        kept, moved = _settle(own, other)
        joined[other.change.name] = kept
        if moved is not None:
            homeless.append(moved)
    for moved in sorted(homeless, key=_age):
        _place(joined, moved)
    return joined


def _settle(own: TeamRecord, other: TeamRecord) -> tuple[TeamRecord, TeamRecord | None]:
    """Which of two records keeps the name, and the one that needs another."""
    if own.change.id == other.change.id:
        first, second = sorted((own, other), key=_age)
        return _knowing(first, second.after), None
    if own.change.id in other.after:
        return _knowing(other, own.after), None
    if other.change.id in own.after:
        return _knowing(own, other.after), None
    first, second = sorted((own, other), key=_age)
    if first.change.text is None or first.change.text == second.change.text:
        return _knowing(second, (first.change.id, *first.after)), None
    settled = _knowing(first, (second.change.id, *second.after))
    return settled, None if second.change.text is None else second


def _place(joined: Records, moved: TeamRecord) -> None:
    """Give a record the next free name, unless it already has one from before."""
    name, mark = moved.change.name, split_id(moved.change.id)[1]
    number = 2
    while True:
        end = f"-{number}"
        new = name[: MAX_NAME_CHARS - len(end)] + end
        change = replace(moved.change, name=new, id=f"{TEAM}:{mark}:{new}")
        held = joined.get(new)
        if held is None:
            joined[new] = TeamRecord(change)
            return
        if change.id == held.change.id or change.id in held.after:
            return
        number += 1


def _age(record: TeamRecord) -> tuple[float, str]:
    return record.change.at, record.change.id


def _knowing(record: TeamRecord, more: Iterable[str]) -> TeamRecord:
    newest, *older = [one for one in more if one != record.change.id] or [None]
    if newest is None:
        return record
    return replace(record, after=_joined((newest, *record.after), older))


def _joined(first: Iterable[str], second: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*first, *second)))[:MAX_AFTER]
