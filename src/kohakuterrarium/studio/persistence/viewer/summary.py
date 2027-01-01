"""Overview-tab summary builder for the Session Viewer.

Builds overview totals, hot turns, and event-derived counters for persisted
sessions.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.tally import Did, TurnTally
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.studio.persistence.session_index.relations import forks_of
from kohakuterrarium.studio.persistence.viewer.agents import (
    viewer_agent_names as _agents_for_summary,
)
from kohakuterrarium.studio.persistence.viewer.costs import with_costs
from kohakuterrarium.studio.persistence.viewer.rollups import (
    COST_NOTES,
    Usage,
    _as_float,
    _add_usage,
    _aggregate_rollup_contributions,
    cost_notes,
    creature_total_usage,
    list_agent_namespaces,
    no_usage,
    own_usage,
    rollup_contributions,
    side_total_usage,
    subagent_total_usage,
    turn_rows,
    usage_totals,
)


def _aggregate_rollups(
    rollups: Iterable[dict], *, count_by_agent: bool = False
) -> dict[str, Any]:
    """Sum rollup rows while preserving the selected turn-count semantics.

    Agent views count unique turn indexes. Session-wide views count each
    non-sub-agent controller contribution to preserve multi-agent loop totals.
    """
    prompt = completion = cached = 0
    cost_usd = 0.0
    cost_seen = False
    notes = dict.fromkeys(COST_NOTES, 0)
    rows = list(rollups)
    seen_turns: set[int] = set()
    for r in rows:
        ti = r.get("turn_index")
        if isinstance(ti, int) and ti > 0:
            seen_turns.add(ti)
        prompt += int(r.get("tokens_in") or 0)
        completion += int(r.get("tokens_out") or 0)
        cached += int(r.get("tokens_cached") or 0)
        for name, value in cost_notes(r).items():
            notes[name] += value
        c = r.get("cost_usd")
        if c is not None:
            try:
                cost_usd += float(c)
                cost_seen = True
            except (TypeError, ValueError):
                pass
    if count_by_agent:
        turns = 0
        for row in rows:
            breakdown = row.get("breakdown") or []
            if breakdown:
                turns += sum(1 for item in breakdown if item.get("kind") != "subagent")
            else:
                turns += 1
    else:
        turns = len(seen_turns) or len(rows)
    return {
        "turns": turns,
        "tokens": {"prompt": prompt, "completion": completion, "cached": cached},
        "cost_usd": cost_usd if cost_seen else None,
        **notes,
    }


def _diagnostics(tally: TurnTally) -> dict[str, Any]:
    """Tool calls, and the turns with a failure or a compaction."""
    return {
        "tool_calls": tally.calls,
        "error_turns": tally.turns_that(Did.ANY_FAILED),
        "compact_turns": tally.turns_that(Did.ANY_COMPACTED),
    }


def _namespace_summary_stats(
    store: SessionStore, name: str, kind: str, *, for_graph: bool
) -> tuple[list[Any], tuple[dict[str, Any], ...] | None, dict[str, Any]]:
    """Return turn rows, usage, and diagnostics for one namespace.

    The usage is that of the whole namespace, of its sub-agents alone, and of the side
    conversations among these.
    """
    used, stored = Usage.of(store, name), store.list_turn_rollups(name)
    if not for_graph:
        return turn_rows(name, used, stored), None, _diagnostics(used.tally)
    rows: list[Any] = list(rollup_contributions(name, kind, used, stored))
    usage = (
        creature_total_usage(used.events, stored),
        subagent_total_usage(used.events),
        side_total_usage(used.events),
    )
    return rows, usage, _diagnostics(used.tally)


def build_subagent_usage(
    store: SessionStore, session_name: str, *, gone: bool = False
) -> dict[str, Any]:
    """What the sub-agents used, and what each creature that left did, without the log.

    ``left`` holds the creatures that are in the record and not among the ``present``
    ones of its graph, all of them when they are ``gone``. A record without a graph says
    neither. ``side_conversations`` is
    the part of ``subagents`` that the user's own questions beside the chat used.
    """
    used, sides = no_usage(), no_usage()
    creatures = (store.load_meta().get(MANIFEST_KEY) or {}).get("creatures") or ()
    present = set() if gone else {creature["name"] for creature in creatures}
    left = []
    for name, kind in list_agent_namespaces(store):
        events = with_costs(store.subagent_events(name))
        children = subagent_total_usage(events)
        _add_usage(used, children)
        _add_usage(sides, side_total_usage(events))
        if (present or gone) and kind == "main" and name not in present:
            own = usage_totals(own_usage(store, name))
            left.append({"name": name, **own, "subagents": usage_totals(children)})
    return {
        "session_name": session_name,
        "totals": {
            "subagents": usage_totals(used),
            "side_conversations": usage_totals(sides),
        },
        "present": sorted(present),
        "left": left,
    }


def build_summary_payload(
    store: SessionStore, session_name: str, agent: str | None
) -> dict[str, Any]:
    """Aggregate stats for the Overview tab.

    When ``agent`` is omitted, sums across every agent listed in
    ``meta["agents"]``. Hot turns are the top-5 by cost; turns without a known
    cost come after them, by total tokens.
    """
    meta = store.load_meta()
    agents = _agents_for_summary(meta, store, agent)
    names = list_agent_namespaces(store) if agent is None else [(agents[0], "main")]
    contributions: dict[str, list[Any]] = {}
    diagnostics: dict[str, dict[str, Any]] = {}
    graph, subagents, sides = no_usage(), no_usage(), no_usage()
    for name, kind in names:
        rows, usage, diag = _namespace_summary_stats(
            store, name, kind, for_graph=agent is None
        )
        contributions[name] = rows
        diagnostics[name] = diag
        if usage is not None:
            for whole, part in zip((graph, subagents, sides), usage):
                _add_usage(whole, part)

    if agent is None:
        flat_rollups = _aggregate_rollup_contributions(
            contrib for name, _kind in names for contrib in contributions[name]
        )
    else:
        flat_rollups = contributions[agents[0]]

    totals = _aggregate_rollups(flat_rollups, count_by_agent=agent is None)

    if agent is None:
        # Channel-driven cycles lack turn indexes, so graph token and cost
        # totals use the turn-agnostic sum. Turn counts and hot turns retain
        # their positive-turn-index semantics.
        whole = usage_totals(graph)
        if whole["cost_usd"] is None:
            del whole["cost_usd"]
        totals.update(
            whole,
            subagents=usage_totals(subagents),
            side_conversations=usage_totals(sides),
        )

    def _hot_key(r: dict) -> tuple[bool, float]:
        cost = _as_float(r.get("cost_usd"))
        tokens = float(r.get("tokens_in") or 0) + float(r.get("tokens_out") or 0)
        return (cost is not None, tokens if cost is None else cost)

    hot_sorted = sorted(flat_rollups, key=_hot_key, reverse=True)[:5]
    hot_turns = [
        {
            "agent": r.get("agent"),
            "turn_index": r.get("turn_index"),
            "cost_usd": r.get("cost_usd"),
            **cost_notes(r),
            "tokens_in": r.get("tokens_in"),
            "tokens_out": r.get("tokens_out"),
        }
        for r in hot_sorted
    ]

    event_totals: dict[str, Any] = {
        "tool_calls": 0,
        "error_turns": [],
        "compact_turns": [],
    }
    for a in agents:
        namespace = str(a)
        if namespace not in diagnostics:
            diagnostics[namespace] = _diagnostics(store.usage_events(namespace)[1])
        per_agent = diagnostics[namespace]
        event_totals["tool_calls"] += per_agent["tool_calls"]
        event_totals["error_turns"].extend(per_agent["error_turns"])
        event_totals["compact_turns"].extend(per_agent["compact_turns"])
    event_totals["error_turns"] = sorted(set(event_totals["error_turns"]))
    event_totals["compact_turns"] = sorted(set(event_totals["compact_turns"]))

    forks = len(forks_of(Path(store.path), meta))
    attached = sum("plugin" not in one for one in store.discover_attached_agents())

    return {
        "session_name": session_name,
        "session_id": str(meta.get("session_id") or session_name),
        "format_version": meta.get("format_version"),
        "status": meta.get("status"),
        "created_at": meta.get("created_at"),
        "last_active": meta.get("last_active"),
        "config_type": meta.get("config_type"),
        "config_path": meta.get("config_path"),
        "agents": agents,
        "lineage": meta.get("lineage") or {},
        "totals": {
            **totals,
            "tool_calls": event_totals["tool_calls"],
            "errors": len(event_totals["error_turns"]),
            "compacts": len(event_totals["compact_turns"]),
            "forks": forks,
            "attached_agents": attached,
        },
        "hot_turns": hot_turns,
        "error_turns": event_totals["error_turns"],
        "compact_turns": event_totals["compact_turns"],
    }
