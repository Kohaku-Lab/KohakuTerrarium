"""The recorded token use of one session file, each token once."""

import os
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium import __version__
from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.llm.cost import COST_FIELDS, cost_fields
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.carried import without_carried
from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.viewer.costs import with_models
from kohakuterrarium.studio.persistence.viewer.rollups import (
    list_agent_namespaces,
    Usage,
)

_CHILD = frozenset({"subagent_token_usage", "subagent_result"})


@dataclass(frozen=True, slots=True)
class Used:
    """Tokens one creature used at one moment, with their cost as in ``llm.cost``.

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

    @property
    def costs(self) -> dict[str, float]:
        return dict(zip(COST_FIELDS, self.cost))


def _number(event: dict[str, Any], *names: str) -> int:
    value = next((event[name] for name in names if event.get(name)), 0)
    return int(value) if isinstance(value, (int, float)) else 0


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
    )


def _total(event: dict[str, Any]) -> int:
    both = _number(event, "prompt_tokens", "tokens_in")
    both += _number(event, "completion_tokens", "tokens_out")
    return _number(event, "total_tokens") or both


def counting(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The events whose tokens count, as the Cost page counts them.

    The total of a turn stands for its calls, and the largest report of a
    sub-agent for the others of the same job.
    """
    turns: dict[Any, list[dict[str, Any]]] = {}
    calls: dict[Any, list[dict[str, Any]]] = {}
    jobs: dict[str, dict[str, Any]] = {}
    out = []
    for event in without_carried(events):
        kind = event.get("type")
        turn = event.get("turn_index") or event.get("spawned_in_turn") or 0
        if kind == "turn_token_usage":
            turns.setdefault(turn, []).append(event)
        elif kind == "token_usage":
            calls.setdefault(turn, []).append(event)
        elif kind in COMPACTION_ENDS:
            out.append(event)
        elif kind in _CHILD:
            job = str(event.get("job_id") or "")
            if not job:
                out.append(event)
            elif job not in jobs or _total(event) >= _total(jobs[job]):
                jobs[job] = event
    for rows in ({**calls, **turns}).values():
        out += rows
    return [event for event in [*out, *jobs.values()] if _total(event)]


def recorded(store: SessionStore) -> list[Used]:
    """Everything a session used; sub-agents and helpers count for their creature."""
    rows = []
    for name, _kind in list_agent_namespaces(store):
        creature = name.partition(":attached:")[0]
        events = counting(with_models(Usage.of(store, name).events))
        rows += [_used(event, creature) for event in events]
    return rows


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


def recorded_in(path: Path, index: SessionIndex) -> list[Used]:
    """:func:`recorded` of a session file, read again only when it has changed.

    ``index`` keeps it, for this KT, whose prices are in it.
    """
    state = [__version__, *_state_of(path)]
    kept = index.known_use(path.name)
    if kept is not None and kept.get("state") == state:
        return [Used(*row[:-2], tuple(row[-2]), tuple(row[-1])) for row in kept["rows"]]
    store = SessionStore.open_readonly(path, snapshot=True)
    try:
        rows = recorded(store)
    finally:
        store.close(update_status=False)
    index.keep_use(path.name, {"state": state, "rows": [astuple(row) for row in rows]})
    return rows


__all__ = ["Used", "counting", "recorded", "recorded_in"]
