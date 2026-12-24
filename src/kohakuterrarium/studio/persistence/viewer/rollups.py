"""Turn-rollup data fallback for the Session Viewer.

The Trace, Cost, and Overview tabs consume per-turn rows from the
``turn_rollup`` KVault table. Archival or in-progress sessions may lack those
rows, so this module derives the same shape from persisted events.

Vertical sub-agent usage is attributed to the parent turn from
``subagent_result`` and ``subagent_token_usage`` events. This keeps failed or
interrupted sub-agents visible in trace and cost totals.
"""

from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.compact.shown import COMPACTION_ENDS
from kohakuterrarium.llm.cost import COST_FIELDS
from kohakuterrarium.session.history.replay import dedupe_adjacent_duplicate_events
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.carried import without_carried
from kohakuterrarium.studio.persistence.viewer.costs import with_costs

# Summary and rollup views must classify the same event types as errors.
ERROR_EVENT_TYPES = frozenset({"tool_error", "subagent_error", "processing_error"})
_TOKEN_EVENT_TYPES = frozenset({"token_usage", "turn_token_usage"})
_SUBAGENT_TOKEN_EVENT_TYPES = frozenset({"subagent_token_usage", "subagent_result"})
# What ``cost_usd`` does not say: the part a subscription pays, the tokens it
# pays, and the tokens without a known price.
COST_NOTES = tuple(name for name in COST_FIELDS if name != "cost_usd")
_FAILED_FINAL_STATES = frozenset({"error", "interrupted", "cancelled"})


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def priced_events(events: list[dict]) -> list[dict]:
    """The events of one agent, each once, with the cost of their tokens."""
    return with_costs(dedupe_adjacent_duplicate_events(events))


def cost_notes(record: dict[str, Any]) -> dict[str, float]:
    """The cost notes of ``record``, 0 where it has none."""
    return {name: _as_float(record.get(name)) or 0 for name in COST_NOTES}


def _cost_of(record: dict[str, Any]) -> dict[str, Any]:
    """The cost of ``record``; ``None`` dollars when none of its tokens has a price."""
    cost, notes = _as_float(record.get("cost_usd")), cost_notes(record)
    unknown = not cost and notes["unpriced_tokens"]
    return {"cost_usd": None if unknown else cost, **notes}


def _event_turn_index(evt: dict) -> int | None:
    """Return the turn bucket for an event, if it has one."""
    for key in ("turn_index", "spawned_in_turn"):
        value = evt.get(key)
        if isinstance(value, int) and value > 0:
            return value
    return None


def _empty_row(agent: str, turn_index: int) -> dict[str, Any]:
    return {
        "agent": agent,
        "turn_index": turn_index,
        "started_at": None,
        "ended_at": None,
        "tokens_in": 0,
        "tokens_out": 0,
        "tokens_cached": 0,
        "cost_usd": None,
        **dict.fromkeys(COST_NOTES, 0),
        "tool_calls": 0,
        "has_error": False,
        "compacted": False,
    }


def _ensure_row(by_turn: dict[int, dict[str, Any]], agent: str, turn: int) -> dict:
    row = by_turn.get(turn)
    if row is None:
        row = _empty_row(agent, turn)
        by_turn[turn] = row
    return row


def _touch_time(row: dict, evt: dict) -> None:
    ts = evt.get("ts")
    if ts is None:
        return
    if row["started_at"] is None or ts < row["started_at"]:
        row["started_at"] = ts
    if row["ended_at"] is None or ts > row["ended_at"]:
        row["ended_at"] = ts


def _usage_from_event(evt: dict) -> dict[str, Any]:
    prompt = evt.get("prompt_tokens", evt.get("tokens_in"))
    completion = evt.get("completion_tokens", evt.get("tokens_out"))
    cached = evt.get("cached_tokens", evt.get("tokens_cached"))
    tokens_in = _as_int(prompt)
    tokens_out = _as_int(completion)
    total = _as_int(evt.get("total_tokens"))
    if total <= 0:
        total = tokens_in + tokens_out
    return {
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "tokens_cached": _as_int(cached),
        "total_tokens": total,
        **_cost_of(evt),
    }


def _usage_has_value(usage: dict[str, Any]) -> bool:
    return bool(
        usage.get("tokens_in")
        or usage.get("tokens_out")
        or usage.get("tokens_cached")
        or usage.get("total_tokens")
        or usage.get("cost_usd") is not None
    )


def _with_usage_fallback(evt: dict, fallback: dict | None) -> dict:
    if not fallback:
        return evt
    merged = dict(evt)
    for primary, alias in (
        ("prompt_tokens", "tokens_in"),
        ("completion_tokens", "tokens_out"),
        ("cached_tokens", "tokens_cached"),
        ("total_tokens", "total_tokens"),
    ):
        current = _as_int(merged.get(primary, merged.get(alias)))
        other = _as_int(fallback.get(primary, fallback.get(alias)))
        if current <= 0 and other > 0:
            merged[primary] = other
    if merged.get("cost_usd") is None and fallback.get("cost_usd") is not None:
        merged["cost_usd"] = fallback.get("cost_usd")
        merged.update(cost_notes(fallback))
    return merged


def _add_usage(row: dict, usage: dict[str, Any]) -> None:
    row["tokens_in"] += _as_int(usage.get("tokens_in"))
    row["tokens_out"] += _as_int(usage.get("tokens_out"))
    row["tokens_cached"] += _as_int(usage.get("tokens_cached"))
    cost = usage.get("cost_usd")
    if cost is not None:
        row["cost_usd"] = float(row["cost_usd"] or 0) + float(cost)
    for name, value in cost_notes(usage).items():
        row[name] = (row.get(name) or 0) + value


def _is_subagent_token_event(evt: dict) -> bool:
    return evt.get("type") in _SUBAGENT_TOKEN_EVENT_TYPES


def _subagent_failed(evt: dict) -> bool:
    if evt.get("type") != "subagent_result":
        return False
    final_state = str(evt.get("final_state") or "").lower()
    return bool(
        evt.get("success") is False
        or evt.get("error")
        or evt.get("interrupted")
        or evt.get("cancelled")
        or final_state in _FAILED_FINAL_STATES
    )


def _event_failed(evt: dict) -> bool:
    """Return whether one persisted event represents failed work."""
    if evt.get("type") in ERROR_EVENT_TYPES or _subagent_failed(evt):
        return True
    if (
        evt.get("success") is False
        or bool(evt.get("error"))
        or bool(evt.get("interrupted"))
        or bool(evt.get("cancelled"))
        or str(evt.get("final_state") or "").lower() in _FAILED_FINAL_STATES
    ):
        return True
    if evt.get("type") != "tool_result":
        return False
    exit_code = evt.get("exit_code")
    if exit_code in (None, ""):
        return False
    try:
        return int(exit_code) != 0
    except (TypeError, ValueError):
        return False


def _add_usage_bucket(
    buckets: dict[int, dict[str, Any]], turn: int, usage: dict[str, Any]
) -> None:
    bucket = buckets.setdefault(
        turn,
        {
            "tokens_in": 0,
            "tokens_out": 0,
            "tokens_cached": 0,
            "cost_usd": None,
            **dict.fromkeys(COST_NOTES, 0),
        },
    )
    _add_usage(bucket, usage)


def derive_own_turns_from_events(events: list[dict], agent: str) -> list[dict]:
    """Derive creature-owned per-turn rows from raw events.

    ``turn_token_usage`` is authoritative when present; per-call
    ``token_usage`` is only a fallback for turns without that total. Sub-agent
    usage is excluded so callers can merge it exactly once.
    """
    by_turn: dict[int, dict[str, Any]] = {}
    token_usage: dict[int, dict[str, Any]] = {}
    turn_usage: dict[int, dict[str, Any]] = {}

    for evt in without_carried(events):
        ti = _event_turn_index(evt)
        if ti is None:
            continue
        row = _ensure_row(by_turn, agent, ti)
        _touch_time(row, evt)
        etype = evt.get("type")
        if etype in _TOKEN_EVENT_TYPES:
            usage = _usage_from_event(evt)
            if etype == "turn_token_usage":
                _add_usage_bucket(turn_usage, ti, usage)
            else:
                _add_usage_bucket(token_usage, ti, usage)
        elif etype == "tool_call":
            row["tool_calls"] += 1
        elif _event_failed(evt):
            row["has_error"] = True
        elif etype in ("compact_complete", "compact_replace"):
            row["compacted"] = True

    for ti, row in by_turn.items():
        usage = turn_usage.get(ti) or token_usage.get(ti)
        if usage:
            _add_usage(row, usage)
    return [by_turn[k] for k in sorted(by_turn.keys())]


def _compaction_usage(events: list[dict]) -> dict[int, dict[str, Any]]:
    """What the summaries of compactions used, by turn; 0 is outside of any."""
    by_turn: dict[int, dict[str, Any]] = {}
    for evt in without_carried(events):
        if evt.get("type") in COMPACTION_ENDS and "prompt_tokens" in evt:
            turn = _event_turn_index(evt) or 0
            _add_usage_bucket(by_turn, turn, _usage_from_event(evt))
    return by_turn


def _subagent_label(parent: str, name: str, index: int) -> str:
    return f"{parent}:subagent:{name}:{index}"


def _subagent_name_from_event(evt: dict) -> str:
    raw = evt.get("name") or evt.get("subagent") or evt.get("subagent_name")
    if raw:
        return str(raw)
    job_id = str(evt.get("job_id") or "")
    if job_id.startswith("agent_") and "_" in job_id[len("agent_") :]:
        return job_id[len("agent_") :].rsplit("_", 1)[0]
    return "subagent"


def derive_subagent_turns_from_events(events: list[dict], parent: str) -> list[dict]:
    """Return one usage contribution per vertical sub-agent job.

    Sub-agents do not own session event namespaces. Final usage arrives on
    the parent's ``subagent_result`` event, while interrupted jobs may only
    have ``subagent_token_usage`` snapshots. Collapsing both by ``job_id``
    prevents duplicate attribution when both forms exist.
    """
    pending_updates: dict[str, dict[str, Any]] = {}
    result_rows: list[dict[str, Any]] = []
    anonymous: list[dict[str, Any]] = []
    for evt in without_carried(events):
        if not _is_subagent_token_event(evt):
            continue
        ti = _event_turn_index(evt)
        if ti is None:
            continue
        usage = _usage_from_event(evt)
        failed = _subagent_failed(evt)
        if not failed and not _usage_has_value(usage):
            continue
        etype = evt.get("type")
        if (
            etype == "subagent_result"
            and not failed
            and usage.get("total_tokens", 0) <= 0
            and usage.get("tokens_cached", 0) <= 0
        ):
            continue
        job_id = str(evt.get("job_id") or "")
        if not job_id:
            anonymous.append(evt)
            continue
        if etype == "subagent_result":
            result_rows.append(
                _with_usage_fallback(evt, pending_updates.pop(job_id, None))
            )
            continue
        previous = pending_updates.get(job_id)
        previous_usage = _usage_from_event(previous) if previous else {}
        if previous is None or usage.get("total_tokens", 0) >= previous_usage.get(
            "total_tokens", 0
        ):
            pending_updates[job_id] = evt

    rows: list[dict[str, Any]] = []
    events_to_rows = result_rows + list(pending_updates.values()) + anonymous
    per_name_counts: dict[str, int] = {}
    for evt in events_to_rows:
        ti = _event_turn_index(evt)
        if ti is None:
            continue
        usage = _usage_from_event(evt)
        failed = _subagent_failed(evt)
        name = _subagent_name_from_event(evt)
        job_id = str(evt.get("job_id") or "")
        counter_key = job_id or name
        row_index = per_name_counts.get(counter_key, 0)
        per_name_counts[counter_key] = row_index + 1
        row = _empty_row(_subagent_label(parent, name, row_index), ti)
        row.update(
            {
                "parent_agent": parent,
                "subagent_name": name,
                "job_id": job_id,
                "started_at": evt.get("ts"),
                "ended_at": evt.get("ts"),
                "has_error": failed,
                "tools_used": evt.get("tools_used", []),
            }
        )
        _add_usage(row, usage)
        rows.append(row)
    return rows


def _merge_subagents(
    parent_rows: list[dict], sub_rows: list[dict], agent: str
) -> list[dict]:
    by_turn: dict[int, dict[str, Any]] = {}
    for row in parent_rows:
        ti = row.get("turn_index")
        if isinstance(ti, int) and ti > 0:
            by_turn[ti] = dict(row)
    for sub in sub_rows:
        ti = sub.get("turn_index")
        if not isinstance(ti, int) or ti <= 0:
            continue
        row = by_turn.get(ti)
        if row is None:
            row = _empty_row(agent, ti)
            by_turn[ti] = row
        _add_usage(row, _usage_from_event_for_row(sub))
        sa = sub.get("started_at")
        ea = sub.get("ended_at")
        if sa is not None and (row.get("started_at") is None or sa < row["started_at"]):
            row["started_at"] = sa
        if ea is not None and (row.get("ended_at") is None or ea > row["ended_at"]):
            row["ended_at"] = ea
        if sub.get("has_error"):
            row["has_error"] = True
        row.setdefault("subagent_breakdown", []).append(
            {
                "agent": sub.get("agent"),
                "subagent_name": sub.get("subagent_name"),
                "job_id": sub.get("job_id", ""),
                "tokens_in": sub.get("tokens_in", 0),
                "tokens_out": sub.get("tokens_out", 0),
                "tokens_cached": sub.get("tokens_cached", 0),
                "cost_usd": sub.get("cost_usd"),
                **cost_notes(sub),
                "has_error": bool(sub.get("has_error")),
            }
        )
    return [by_turn[k] for k in sorted(by_turn.keys())]


def _usage_from_event_for_row(row: dict) -> dict[str, Any]:
    return {
        "tokens_in": _as_int(row.get("tokens_in")),
        "tokens_out": _as_int(row.get("tokens_out")),
        "tokens_cached": _as_int(row.get("tokens_cached")),
        **_cost_of(row),
    }


def derive_turns_from_events(events: list[dict], agent: str) -> list[dict]:
    """Derive per-turn rows including creature and vertical sub-agent usage."""
    own_rows = _own_rollups_from_events(agent, events, [])
    sub_rows = derive_subagent_turns_from_events(events, agent)
    return _merge_subagents(own_rows, sub_rows, agent)


def _merge_own_rollups(stored: list[dict], derived: list[dict]) -> list[dict]:
    """Keep stored usage while overlaying diagnostics derived from events."""
    by_turn = {row.get("turn_index"): {**row, **_cost_of(row)} for row in stored}
    for diagnostic in derived:
        turn = diagnostic.get("turn_index")
        row = by_turn.get(turn)
        if row is None:
            by_turn[turn] = dict(diagnostic)
            continue
        if row.get("cost_usd") is None:
            row["cost_usd"] = diagnostic.get("cost_usd")
            row.update(cost_notes(diagnostic))
        row["tool_calls"] = max(
            _as_int(row.get("tool_calls")), _as_int(diagnostic.get("tool_calls"))
        )
        row["has_error"] = bool(row.get("has_error") or diagnostic.get("has_error"))
        row["compacted"] = bool(row.get("compacted") or diagnostic.get("compacted"))
        for field in ("started_at", "ended_at"):
            if row.get(field) is None and diagnostic.get(field) is not None:
                row[field] = diagnostic[field]
    for row in by_turn.values():
        if row["cost_usd"] is None:
            tokens = _as_int(row.get("tokens_in")) + _as_int(row.get("tokens_out"))
            row["unpriced_tokens"] = row["unpriced_tokens"] or tokens
    return sorted(by_turn.values(), key=lambda row: _as_int(row.get("turn_index")))


def _own_rollups_from_events(
    agent: str, events: list[dict], stored: list[dict]
) -> list[dict]:
    """Own-turn rows, stored or derived, with what the compactions of a turn used."""
    rows = derive_own_turns_from_events(events, agent)
    if stored:
        rows = _merge_own_rollups(stored, rows)
    by_turn = {row.get("turn_index"): row for row in rows}
    for turn, usage in _compaction_usage(events).items():
        if turn in by_turn:
            _add_usage(by_turn[turn], usage)
    return rows


def _own_rollups_or_derived(
    store: SessionStore, agent: str, events: list[dict] | None = None
) -> list[dict]:
    if events is None:
        events = priced_events(store.get_events(agent))
    return _own_rollups_from_events(agent, events, store.list_turn_rollups(agent))


def rollups_or_derived(store: SessionStore, agent: str) -> list[dict]:
    """Return full turn rows for ``agent`` including sub-agent tokens."""
    events = priced_events(store.get_events(agent))
    own_rows = _own_rollups_or_derived(store, agent, events)
    sub_rows = derive_subagent_turns_from_events(events, agent)
    return _merge_subagents(own_rows, sub_rows, agent)


def list_agent_namespaces(store: SessionStore) -> list[tuple[str, str]]:
    """Return each event-producing agent namespace and its kind.

    ``main`` covers metadata-listed and event-discovered top-level agents;
    ``attached`` covers ``<host>:attached:<role>:<seq>`` namespaces. First-seen
    order keeps breakdowns deterministic across requests.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    meta = store.load_meta()
    for name in meta.get("agents") or []:
        if isinstance(name, str) and name and name not in seen:
            out.append((name, "main"))
            seen.add(name)
    for name in store.discover_agents_from_events():
        if name not in seen:
            out.append((name, "main"))
            seen.add(name)
    for entry in store.discover_attached_agents():
        ns = entry.get("namespace") or ""
        if ns and ns not in seen:
            out.append((ns, "attached"))
            seen.add(ns)
    return out


def _empty_aggregate(turn_index: int) -> dict:
    return {
        "turn_index": turn_index,
        "started_at": None,
        "ended_at": None,
        "tokens_in": 0,
        "tokens_out": 0,
        "tokens_cached": 0,
        "cost_usd": None,
        **dict.fromkeys(COST_NOTES, 0),
        "tool_calls": 0,
        "has_error": False,
        "compacted": False,
        "breakdown": [],
    }


def _iter_rollup_contributions_from_events(
    name: str, kind: str, events: list[dict], stored: list[dict]
) -> Iterable[tuple[str, str, dict]]:
    """Yield (contrib_name, kind, row) from preloaded deduped events and stored rows."""
    for row in _own_rollups_from_events(name, events, stored):
        yield name, kind, row
    for row in derive_subagent_turns_from_events(events, name):
        yield row.get("agent") or name, "subagent", row


def _iter_rollup_contributions(store: SessionStore, name: str, kind: str):
    events = priced_events(store.get_events(name))
    stored = store.list_turn_rollups(name)
    yield from _iter_rollup_contributions_from_events(name, kind, events, stored)


def _aggregate_rollup_contributions(
    contributions: Iterable[tuple[str, str, dict]],
) -> list[dict]:
    """Fold (name, kind, row) contributions into per-turn aggregates."""
    by_turn: dict[int, dict] = {}
    for contrib_name, contrib_kind, row in contributions:
        ti = row.get("turn_index")
        if not isinstance(ti, int) or ti <= 0:
            continue
        agg = by_turn.get(ti)
        if agg is None:
            agg = _empty_aggregate(ti)
            by_turn[ti] = agg
        tin = int(row.get("tokens_in") or 0)
        tout = int(row.get("tokens_out") or 0)
        tcached = int(row.get("tokens_cached") or 0)
        tcalls = int(row.get("tool_calls") or 0)
        agg["tokens_in"] += tin
        agg["tokens_out"] += tout
        agg["tokens_cached"] += tcached
        agg["tool_calls"] += tcalls
        notes = cost_notes(row)
        for note, value in notes.items():
            agg[note] += value
        cost = row.get("cost_usd")
        if cost is not None:
            try:
                agg["cost_usd"] = float(agg["cost_usd"] or 0) + float(cost)
            except (TypeError, ValueError):
                pass
        sa = row.get("started_at")
        ea = row.get("ended_at")
        if sa is not None and (agg["started_at"] is None or sa < agg["started_at"]):
            agg["started_at"] = sa
        if ea is not None and (agg["ended_at"] is None or ea > agg["ended_at"]):
            agg["ended_at"] = ea
        if row.get("has_error"):
            agg["has_error"] = True
        if row.get("compacted"):
            agg["compacted"] = True
        agg["breakdown"].append(
            {
                "agent": contrib_name,
                "kind": contrib_kind,
                "tokens_in": tin,
                "tokens_out": tout,
                "tokens_cached": tcached,
                "cost_usd": cost,
                **notes,
                "tool_calls": tcalls,
            }
        )
    return [by_turn[k] for k in sorted(by_turn.keys())]


def aggregate_turn_rollups(store: SessionStore) -> list[dict]:
    """Sum main, attached, and vertical sub-agent contributions by turn."""
    return _aggregate_rollup_contributions(
        contrib
        for name, kind in list_agent_namespaces(store)
        for contrib in _iter_rollup_contributions(store, name, kind)
    )


def sum_turns(rows: Iterable[dict]) -> list[dict]:
    """Aggregated turn rows of several sessions as those of one, in the order of turns."""
    by_turn: dict[int, dict] = {}
    for row in rows:
        turn = row["turn_index"]
        total = by_turn.setdefault(turn, _empty_aggregate(turn))
        _add_usage(total, row)
        total["tool_calls"] += _as_int(row.get("tool_calls"))
        for key, pick in (("started_at", min), ("ended_at", max)):
            known = [one[key] for one in (total, row) if one.get(key) is not None]
            total[key] = pick(known, default=None)
        for flag in ("has_error", "compacted"):
            total[flag] = bool(total[flag] or row.get(flag))
        total["breakdown"].extend(row.get("breakdown") or ())
    return [by_turn[turn] for turn in sorted(by_turn)]


def _saved_cost(row: dict) -> dict[str, Any]:
    """The cost a saved turn row names, or ``{}``."""
    cost = _cost_of(row)
    return {} if cost["cost_usd"] is None else cost


def subagent_total_usage(events: list[dict]) -> dict[str, Any]:
    """Usage of the sub-agents of one creature.

    The snapshots of a job collapse to the one with the highest total.
    """
    latest: dict[str, dict] = {}
    anonymous: list[dict] = []
    for evt in filter(_is_subagent_token_event, events):
        usage = _usage_from_event(evt)
        job_id = str(evt.get("job_id") or "")
        if not job_id:
            anonymous.append(usage)
        elif (
            job_id not in latest
            or usage["total_tokens"] >= latest[job_id]["total_tokens"]
        ):
            latest[job_id] = usage
    total = no_usage()
    for usage in [*latest.values(), *anonymous]:
        _add_usage(total, usage)
    return total


def usage_totals(usage: dict[str, Any]) -> dict[str, Any]:
    """Tokens and cost in the shape of ``totals``."""
    return {
        "tokens": {
            "prompt": usage["tokens_in"],
            "completion": usage["tokens_out"],
            "cached": usage["tokens_cached"],
        },
        "cost_usd": usage["cost_usd"],
        **cost_notes(usage),
    }


def _creature_total_usage(events: list[dict], rollups: list[dict]) -> dict[str, Any]:
    """Return turn-agnostic usage of a creature, its sub-agents and compactions.

    Channel-driven cycles may have no positive ``turn_index``, so their usage
    must remain in a turn-less bucket. ``turn_token_usage`` takes precedence
    over per-call usage within each bucket. Sub-agent snapshots collapse once
    by ``job_id`` across all buckets, using the highest cumulative total.
    A turn whose events have no known cost takes the one of its rollup.
    """
    turn_usage: dict[int, dict] = {}
    call_usage: dict[int, dict] = {}

    for evt in events:
        etype = evt.get("type")
        if etype == "turn_token_usage":
            _add_usage_bucket(
                turn_usage, _event_turn_index(evt) or 0, _usage_from_event(evt)
            )
        elif etype == "token_usage":
            _add_usage_bucket(
                call_usage, _event_turn_index(evt) or 0, _usage_from_event(evt)
            )

    total = no_usage()
    saved = {row.get("turn_index"): _saved_cost(row) for row in rollups}
    for bucket in set(turn_usage) | set(call_usage):
        usage = turn_usage.get(bucket) or call_usage.get(bucket)
        cost = saved.pop(bucket, {})
        _add_usage(total, {**usage, **cost} if usage["cost_usd"] is None else usage)
    for cost in saved.values():
        _add_usage(total, cost)
    _add_usage(total, subagent_total_usage(events))
    for usage in _compaction_usage(events).values():
        _add_usage(total, usage)
    return total


def no_usage() -> dict[str, Any]:
    """Usage before any token; ``cost_usd`` is ``None`` until one has a price."""
    return {
        "tokens_in": 0,
        "tokens_out": 0,
        "tokens_cached": 0,
        "cost_usd": None,
        **dict.fromkeys(COST_NOTES, 0),
    }


def graph_total_usage(store: SessionStore) -> dict[str, Any]:
    """Return graph-wide usage without requiring positive turn indexes.

    This includes channel-driven creature cycles and collapses each vertical
    sub-agent job once across all turns. When every creature is user-driven,
    the result matches the turn-bucketed aggregate.
    """
    total = no_usage()
    for name, _kind in list_agent_namespaces(store):
        events = priced_events(store.get_events(name))
        _add_usage(total, _creature_total_usage(events, store.list_turn_rollups(name)))
    return total
