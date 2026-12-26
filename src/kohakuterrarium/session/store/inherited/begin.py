"""Begin the record of a bud in the session of its original (requires blocking)."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.config.settings import keep_setting
from kohakuterrarium.core.scratchpad import entries_until
from kohakuterrarium.core.slips.saved import slips_key
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.conversation.chosen import (
    BRANCH_VIEW_STATE_SUFFIX,
    load_persisted_branch_view,
    persist_branch_view,
)
from kohakuterrarium.session.store.cut import TEAM_MONEY_KEY, USED_BEFORE_KEY
from kohakuterrarium.session.store.identity import CACHE_KEY
from kohakuterrarium.session.store.inherited.begun import Beginning
from kohakuterrarium.session.store.records.allowed import GRANTED
from kohakuterrarium.session.store.records.conversation.lines import LineRow
from kohakuterrarium.session.store.records.conversation.snapshot import (
    branch_path,
    is_checkpoint_key,
)
from kohakuterrarium.session.store.records.plugin_state import (
    plugin_and_key,
    plugin_state_prefix,
    stays_when_forked,
)
from kohakuterrarium.session.store.records.limit_told import LIMIT_TOLD_KEY
from kohakuterrarium.session.store.records.state_rows import is_of_one_file
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.utils.deferred import deferred

newest_through = deferred(
    "kohakuterrarium.session.conversation.older.rows:newest_through"
)

_USAGE = "token_usage"
_CONTEXT = "last_prompt_tokens"
# Rows ``<creature>:<name>`` about what it waits for, has spent or has open.
_ITS_OWN = frozenset(
    {
        "bud",
        _USAGE,
        "triggers",
        "timer_ends",
        "noted_damage",
        BRANCH_VIEW_STATE_SUFFIX,
        GRANTED.strip(":"),
        USED_BEFORE_KEY.strip(":"),
        TEAM_MONEY_KEY.strip(":"),
        LIMIT_TOLD_KEY.strip(":"),
    }
)


@dataclass(frozen=True)
class Taken:
    """How much of the original's conversation a bud begins with.

    ``before`` is the sequence number behind it. ``messages`` are what the model was
    given up to there, or None to read them out of the record. ``branch`` is the turn it
    ends in with the ones before it, and ``is_open`` says that this turn went on.
    ``moment`` is when an earlier end was, None for now.
    """

    before: int
    branch: dict[str, Any]
    messages: list[dict] | None = None
    compact: dict[str, Any] | None = None
    is_open: bool = False
    moment: float | None = None


def taken_after(store: Any, agent: str, turn: int, branch: int | None) -> Taken:
    """The conversation of ``agent`` up to the end of ``turn``, in its shown version."""
    digest, view = store.event_digest(agent), load_persisted_branch_view(store, agent)
    with store.digest_lock:
        wanted = {**(view or {}), **({turn: branch} if branch else {})}
        path = digest.select(wanted)
    chosen = path.get(turn)
    last = None if chosen is None else _last_of(store, agent, (turn, chosen))
    if last is None or branch not in (None, chosen):
        raise InvalidRequestError(f"No turn {turn} of {agent!r} in this session")
    return Taken(
        last[0] + 1,
        {
            "turn_index": turn,
            "branch_id": chosen,
            "parent_branch_path": [
                (one, path[one]) for one in sorted(path) if one < turn
            ],
        },
        moment=last[1],
    )


def _last_of(
    store: Any, agent: str, pair: tuple[int, int]
) -> tuple[int, float | None] | None:
    """The number and the time of the last event of the version ``pair`` of a turn."""
    last = None
    for seq, event in store.iter_events(agent, 0):
        if (event.get("turn_index"), event.get("branch_id")) == pair:
            last = seq, event.get("ts")
    return last


def begin_bud(
    store: Any,
    agent: str,
    bud: str,
    taken: Taken,
    about: dict[str, Any],
    without: Collection[tuple[str, str]] = (),
) -> None:
    """Let ``bud`` begin as ``agent`` was at ``taken``, with its settings of now.

    ``about`` goes into the first event the bud records. ``without`` are the keys of
    plugins, each behind the name of its plugin, whose state is not given on.
    """
    through = _through(store, agent, taken.before)
    with store.as_one():
        _copy_rows(store, agent, bud, without)
        notes = store.load_note_entries(bud)
        if notes is not None and taken.moment is not None:
            store.save_state(bud, notes=entries_until(notes, taken.moment))
        runs = _runs(store, agent, through)
        store.bud(bud, Beginning(agent, taken.before, through, runs), about)
        for question in _asked_before(store, agent, taken.before):
            store.append_event(
                bud, "widget_close", {"widget_id": question, "reason": "superseded"}
            )
        path = branch_path(taken.branch)
        if taken.is_open and path:
            store.append_event(
                bud,
                "processing_end",
                {},
                turn_index=path[-1][0],
                branch_id=path[-1][1],
                parent_branch_path=[tuple(pair) for pair in path[:-1]],
            )
        persist_branch_view(store, bud, dict(path or ()))
        begin = _row_of(taken, path or [], store.agent_max_event_id(bud))
        if taken.messages is None:
            begin = _row_until(store, agent, through, dict(path or ()))
        if begin is not None:
            store.lines.add(bud, begin)


def _row_of(taken: Taken, path: list[list[int]], after: int) -> LineRow:
    compact = taken.compact or {"compact_count": 0, "last_compact_time": 0.0}
    cutoff = taken.branch.get("context_cutoff_event_id") or 0
    return LineRow(0, taken.messages or [], path, after, compact, cutoff)


def _row_until(
    store: Any, agent: str, through: int, view: dict[int, int]
) -> LineRow | None:
    """What ``agent`` had at the event ``through``, as the first row of another."""
    found = newest_through(store, agent, through, view)
    if found is None:
        return None
    place = found["path"], found["after"], found["compact"], found.get("cutoff", 0)
    return LineRow(0, found["messages"], *place)


def _through(store: Any, agent: str, before: int) -> int:
    """The largest event id among the events of ``agent`` below ``before``."""
    seqs = store.event_seqs(agent, 0, before)
    if not seqs:
        return 0
    found = store.get_events_at_seqs(agent, seqs[-1:])
    return max((event.get("event_id") or 0 for event in found.values()), default=0)


def _runs(store: Any, agent: str, through: int) -> dict[str, int]:
    """For each kind of sub-agent, the number behind its last run that is shared."""
    jobs = {
        event.get("job_id")
        for event in store.subagent_events(agent)
        if event.get("event_id", 0) <= through
    }
    keys = [key for key in store.subagent_keys() if key.parent == agent] if jobs else []
    runs: dict[str, int] = {}
    for key, meta in store.subagent_metas(keys).items():
        if meta.get("job_id") in jobs:
            runs[key.name] = max(runs.get(key.name, 0), key.run + 1)
    return runs


def _asked_before(store: Any, agent: str, before: int) -> Iterable[str]:
    """The questions of ``agent`` that were open at ``before``."""
    open_now = store.event_digest(agent)
    with store.digest_lock:
        found = {key: seq < before for key, seq in open_now.questions.items()}
    opened = {key for key, was_there in found.items() if not was_there}
    asked = {key for key, was_there in found.items() if was_there}
    for _, event in store.iter_events(agent, before):
        name = str(event.get("widget_id") or "")
        if event.get("type") == "widget":
            opened.add(name)
        elif event.get("type") == "widget_close" and name not in opened:
            asked.add(name)
    return sorted(asked)


def _copy_rows(
    store: Any, agent: str, bud: str, without: Collection[tuple[str, str]]
) -> None:
    """Give the bud what the session keeps of its original beside the events."""
    prefix, plugins = f"{agent}:", plugin_state_prefix(agent)
    rows = {}
    for key in map(key_text, scan_keys(store.state)):
        if key.startswith(plugins):
            if stays_when_forked(key) or plugin_and_key(key) in without:
                continue
            rows[plugin_state_prefix(bud) + key.removeprefix(plugins)] = key
        own = key.removeprefix(prefix)
        if key == own or ":" in own or own in _ITS_OWN or key == slips_key(agent):
            continue
        if not is_of_one_file(key) and not is_checkpoint_key(key):
            rows[f"{bud}:{own}"] = key
    store.state.update({new: store.state[key] for new, key in rows.items()})
    usage = store.state.get(f"{agent}:{_USAGE}") or {}
    if _CONTEXT in usage:
        store.state[f"{bud}:{_USAGE}"] = {_CONTEXT: usage[_CONTEXT]}
    session_id = store.meta.get("session_id") or ""
    cached_as = store.state.get(f"{agent}:{CACHE_KEY}") or session_id
    keep_setting(store, f"{bud}:{CACHE_KEY}", cached_as)


__all__ = ["Taken", "begin_bud", "taken_after"]
