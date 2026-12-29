"""The recorded token use of one session file, each token once."""

import os
import threading
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from typing import Any

from kohakuterrarium import __version__
from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.llm.cost import COST_FIELDS, cost_fields, made_media
from kohakuterrarium.llm.presets.own_prices import own_prices_mark
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.carried import without_carried
from kohakuterrarium.session.store.events.discovery import is_agent, is_beside
from kohakuterrarium.session.store.events.tally import TurnTally
from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.viewer.costs import ModelsInUse, with_costs
from kohakuterrarium.studio.persistence.viewer.rollups import list_agent_namespaces

_CHILD = frozenset({"subagent_token_usage", "subagent_result"})
# The shape in which the index keeps what a file used.
_LAYOUT = 5
# One reader at a time of each file.
_reading: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)


@dataclass(frozen=True, slots=True)
class Used:
    """What one creature used at one moment, with its cost as in ``llm.cost``.

    ``mark`` is the same for the copies of an event in other session files.
    """

    at: float
    creature: str
    model: str
    tokens_in: int
    tokens_out: int
    cached: int
    cost: tuple[float, ...]
    mark: tuple[Any, ...]
    # The sub-agent or helper that used them, "compaction", or empty for the answers.
    what: str = ""
    # Of its pictures or its video, as in ``llm.media.made``.
    size: str = ""

    @property
    def costs(self) -> dict[str, float]:
        return dict(zip(COST_FIELDS, self.cost))


_FIELDS = tuple(one.name for one in fields(Used))


def _number(event: dict[str, Any], *names: str) -> int:
    value = next((event[name] for name in names if event.get(name)), 0)
    return int(value) if isinstance(value, (int, float)) else 0


def _what(kind: Any, event: dict[str, Any]) -> str:
    if kind in _CHILD:
        return str(event.get("name") or "?")
    return "compaction" if kind in COMPACTION_ENDS else ""


def _used(event: dict[str, Any], creature: str) -> Used:
    tokens_in = _number(event, "prompt_tokens", "tokens_in")
    tokens_out = _number(event, "completion_tokens", "tokens_out")
    at = event.get("ts")
    at = float(at) if isinstance(at, (int, float)) else 0.0
    kind, job = event.get("type"), str(event.get("job_id") or "")
    cost = cost_fields(event)
    return Used(
        at=at,
        creature=creature,
        model=str(event.get("used_model") or "").partition("@")[0],
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cached=_number(event, "cached_tokens", "tokens_cached"),
        cost=tuple(cost.get(name, 0) for name in COST_FIELDS),
        mark=(at, kind, job, tokens_in, tokens_out),
        what=_what(kind, event),
        size=str(event.get("size") or ""),
    )


def _total(event: dict[str, Any]) -> int:
    both = _number(event, "prompt_tokens", "tokens_in")
    both += _number(event, "completion_tokens", "tokens_out")
    return _number(event, "total_tokens") or both


class Counted:
    """What counts of the events of one creature, as the Cost page counts them.

    The total of a turn stands for its calls, and the largest report of a sub-agent for
    the others of the same job. Later events are added to it without the earlier ones:
    ``last`` is the number and id of the last event that is in it.
    """

    def __init__(self, creature: str) -> None:
        self.creature = creature
        self.last: tuple[int, Any] | None = None
        self.models = ModelsInUse()
        self._other: list[Used] = []
        self._turns: dict[int, list[Used]] = {}
        # Of turns without a total.
        self._calls: dict[int, list[Used]] = {}
        # The tokens of the largest report of each job, and that.
        self._jobs: dict[str, tuple[int, Used]] = {}

    @property
    def rows(self) -> list[Used]:
        """Everything that counts, each once."""
        by_turn = [*self._turns.values(), *self._calls.values()]
        found = [*self._other, *(one for rows in by_turn for one in rows)]
        return found + [one for total, one in self._jobs.values() if _says(total, one)]

    def add(self, events: list[dict[str, Any]]) -> None:
        """Count the next events of those that say what was used."""
        for event in without_carried(with_costs(events, self.models, named=True)):
            kind = event.get("type")
            turn = event.get("turn_index") or event.get("spawned_in_turn") or 0
            total, used = _total(event), _used(event, self.creature)
            row = [used] if _says(total, used) else []
            if kind == "turn_token_usage":
                self._calls.pop(turn, None)
                self._turns.setdefault(turn, []).extend(row)
            elif kind == "token_usage":
                if turn not in self._turns:
                    self._calls.setdefault(turn, []).extend(row)
            elif kind in _CHILD and (job := str(event.get("job_id") or "")):
                if job not in self._jobs or total >= self._jobs[job][0]:
                    self._jobs[job] = total, used
            elif kind in _CHILD or kind in COMPACTION_ENDS:
                self._other.extend(row)

    def go_on(self, events: Iterator[tuple[int, Any]]) -> bool:
        """Count what follows ``last``, whose event comes first in ``events``.

        False when that is another one, or when the model of what is counted is only
        named now: then the whole log has to be read.
        """
        tally = TurnTally()
        if self.last is not None:
            seq, before = next(events, (None, None))
            if not isinstance(before, dict):
                return False
            if (seq, before.get("event_id")) != self.last:
                return False
            tally.previous = before
        fresh = []
        for seq, event in events:
            if not isinstance(event, dict):
                continue
            known = len(tally.usage)
            tally.fold(seq, event)
            self.last = seq, event.get("event_id")
            if len(tally.usage) > known:
                fresh.append(event)
        if not self.models.is_known:
            at_start = ModelsInUse.at_start(fresh)
            if at_start.is_known and self.rows:
                return False
            self.models.current = at_start.current
        self.add(fresh)
        return True

    def to_dict(self) -> dict[str, Any]:
        """What :meth:`from_dict` makes it of again."""
        return {
            "creature": self.creature,
            "last": self.last,
            "model": self.models.current,
            "children": self.models.children,
            "other": list(map(astuple, self._other)),
            "turns": [[t, list(map(astuple, one))] for t, one in self._turns.items()],
            "calls": [[t, list(map(astuple, one))] for t, one in self._calls.items()],
            "jobs": [[j, n, astuple(one)] for j, (n, one) in self._jobs.items()],
        }

    @classmethod
    def from_dict(cls, kept: dict[str, Any]) -> "Counted":
        one = cls(kept["creature"])
        one.last = tuple(kept["last"]) if kept["last"] else None
        children = {job: tuple(name) for job, name in kept["children"].items()}
        one.models = ModelsInUse(tuple(kept["model"]), children)
        one._other = list(map(_unpacked, kept["other"]))
        one._turns = {turn: list(map(_unpacked, rows)) for turn, rows in kept["turns"]}
        one._calls = {turn: list(map(_unpacked, rows)) for turn, rows in kept["calls"]}
        one._jobs = {job: (n, _unpacked(row)) for job, n, row in kept["jobs"]}
        return one


def _says(total: int, used: Used) -> bool:
    return bool(total or made_media(used.costs))


def _unpacked(row: Sequence[Any]) -> Used:
    kept = dict(zip(_FIELDS, row))
    return Used(**{**kept, "cost": tuple(kept["cost"]), "mark": tuple(kept["mark"])})


def _creature_of(namespace: str) -> str:
    """Sub-agents and helpers count for their creature."""
    return namespace.partition(":attached:")[0]


def _count(store: SessionStore, name: str) -> Counted:
    """The whole log of ``name``; without ``last`` when it cannot be gone on from."""
    events, _ = store.usage_events(name)
    digest = store.event_digest(name)
    one = Counted(_creature_of(name))
    if digest.complete and digest.last and digest.last[0] + 1 == digest.seq:
        one.last = tuple(digest.last)
    one.models = ModelsInUse.at_start(events)
    one.add(events)
    return one


def _count_all(store: SessionStore) -> dict[str, Counted]:
    return {name: _count(store, name) for name, _ in list_agent_namespaces(store)}


def recorded(store: SessionStore) -> list[Used]:
    """Everything a session used."""
    return [used for one in _count_all(store).values() for used in one.rows]


@dataclass(frozen=True)
class Recorded:
    """What a session file used, and the id of the Gems or agent that started it."""

    rows: list[Used]
    started_by: str = ""

    @classmethod
    def of(cls, kept: dict[str, Any]) -> "Recorded":
        """What :func:`recorded_in` left in the index."""
        counted = map(Counted.from_dict, kept["creatures"].values())
        rows = [used for one in counted for used in one.rows]
        return cls(rows, kept["started_by"])


def _state_of(path: Path) -> tuple[int, ...]:
    """What changes when the file does, also while its writer is at work."""
    state = []
    for file in (str(path), f"{path}-wal"):
        try:
            found = os.stat(file)
        except OSError:
            continue
        # An empty log only says that somebody has read the file.
        state += [found.st_mtime_ns, found.st_size] if found.st_size else []
    return tuple(state)


def _how() -> list[Any]:
    """By what a kept record must have been worked out to be right still."""
    return [__version__, _LAYOUT, own_prices_mark()]


def _starter(meta: Mapping[str, Any]) -> str:
    mark = meta.get("started_by")
    return str(mark.get("id") or "") if isinstance(mark, dict) else ""


def _kept_of(path: Path, index: SessionIndex) -> dict[str, Any] | None:
    kept = index.known_use(path.name)
    return kept if kept is not None and kept.get("how") == _how() else None


def starter_in(path: Path, index: SessionIndex) -> str:
    """The id of the Gems or agent that started a session, without what it used.

    ``index`` keeps it until the file has changed.
    """
    state, kept = list(_state_of(path)), _kept_of(path, index)
    if kept is not None and (kept["started_by"] or kept["state"] == state):
        return kept["started_by"]
    starter = _starter(read_session_meta(path, keys=("started_by",)))
    if kept is None:
        record = {"how": _how(), "state": state, "creatures": None}
        index.keep_use(path.name, {**record, "started_by": starter})
    return starter


def _gone_on(path: Path, creatures: dict[str, dict]) -> tuple[dict, str] | None:
    """What :func:`recorded_in` kept with what was recorded since, and who started it;
    None when the whole file has to be read."""
    counted = {name: Counted.from_dict(kept) for name, kept in creatures.items()}
    if any(one.last is None and one.rows for one in counted.values()):
        return None
    with SessionReadView(path) as view:
        meta = view.load_meta(discover_agents=False)
        names = dict.fromkeys([*meta["agents"], *counted])
        attached = view.attached_to([name for name in names if is_agent(name)])
        there = [one["namespace"] for one in attached]
        for name in dict.fromkeys([*names, *there]):
            if is_beside(name):
                continue
            one = counted.setdefault(name, Counted(_creature_of(name)))
            start = 0 if one.last is None else one.last[0]
            if not one.go_on(view.events_from(name, start)):
                return None
    return counted, _starter(meta)


def _read(path: Path) -> tuple[dict, str]:
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        return _count_all(store), _starter(store.meta)
    finally:
        store.close(update_status=False)


def recorded_in(path: Path, index: SessionIndex) -> Recorded:
    """:func:`recorded` of a session file, of which only what is new is read.

    ``index`` keeps it, for this KT and the user's prices, which are in it. Who asks
    while somebody else reads the file waits for that.
    """
    with _reading[str(path)]:
        state, kept = list(_state_of(path)), _kept_of(path, index)
        creatures = None if kept is None else kept["creatures"]
        if creatures is not None and kept["state"] == state:
            return Recorded.of(kept)
        found = None if creatures is None else _gone_on(path, creatures)
        counted, starter = _read(path) if found is None else found
        record = {name: one.to_dict() for name, one in counted.items()}
        kept = {"how": _how(), "state": state, "creatures": record}
        index.keep_use(path.name, {**kept, "started_by": starter})
        rows = [used for one in counted.values() for used in one.rows]
        return Recorded(rows, starter)


__all__ = ["Recorded", "Used", "recorded", "recorded_in", "starter_in"]
