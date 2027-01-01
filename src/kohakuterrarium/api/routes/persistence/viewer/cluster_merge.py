"""Cross-member payload merges for clustered session views.

Each member store yields its own payload slice; these pure functions combine
them into the single response shape each viewer endpoint returns. Merging is
in-memory work over already-loaded payloads, so routes can run it on the event
loop after dispatching member loads onto worker or affinity threads.
"""

from typing import Any

from kohakuterrarium.studio.persistence.teams.teams import Part, key_of, with_keys
from kohakuterrarium.studio.persistence.viewer.rollups import (
    COST_NOTES,
    _add_usage,
    _as_float,
    _usage_from_event,
    cost_notes,
    no_usage,
    sum_turns,
    usage_totals,
)


def as_removed(answer: Any, part: Part) -> Any:
    """What a part that was removed from a team says of itself, as its team has it: the
    creatures by their keys, and of its tree only what worked beside them."""
    if not isinstance(answer, dict):
        return answer
    left = [
        {
            **one,
            "name": key_of(one["name"], part),
            "shown": part.creatures.get(one["name"], one["name"]),
            "node_id": part.node,
        }
        for one in answer.get("left") or ()
    ]
    beside = [one for one in answer.get("nodes") or () if one.get("type") == "attached"]
    nodes = [
        {
            **one,
            **{key: key_of(one[key], part) for key in ("id", "host") if one.get(key)},
        }
        for one in beside
    ]
    edges = [
        {"from": one["host"], "to": one["id"], "type": "attach"}
        for one in nodes
        if one.get("host")
    ]
    own = {"left": left, "nodes": nodes, "edges": edges}
    return with_keys(answer, part) | {key: own[key] for key in own if key in answer}


def merge_exchanges(
    per_member: list[tuple[str, dict[str, Any]]], session_name: str
) -> dict[str, Any]:
    """The last exchanges of a member that somebody talked to, first of ``session_name``.

    Where that one has no summary, it is told with that of another member.
    """
    ordered = sorted(per_member, key=lambda one: one[0] != session_name)
    answers = [payload for _member_sid, payload in ordered]
    talked = next((one for one in answers if one.get("exchanges")), answers[0])
    about = next((one for one in (talked, *answers) if one.get("summary")), talked)
    keys = ("summary", "summary_source")
    return {**talked, **{key: about[key] for key in keys if key in about}}


def merge_exports(
    per_member: list[tuple[str, dict[str, Any]]], kind: str
) -> dict[str, Any]:
    """One document with the transcripts of all members, one after the other."""
    first, *others = (payload for _member_sid, payload in per_member)
    if kind != "html":
        # Each ends with a new line; Markdown takes another one between two parts.
        between = "\n" if kind == "md" else ""
        return {**first, "body": between.join(p["body"] for p in (first, *others))}
    head, end, foot = first["body"].rpartition("</body>")
    more = (
        payload["body"].partition("<body>")[2].rpartition("</body>")[0]
        for payload in others
    )
    return {**first, "body": "".join((head, *more, end, foot))}


def merge_tree(
    per_member: list[tuple[str, dict[str, Any]]], session_name: str
) -> dict[str, Any]:
    """Merge cluster tree nodes and edges without duplicate identities.

    Each member contributes its attached-agent slice and normally disjoint fork
    lineage. Nodes use first-write-wins deduplication by ``id`` so a creature
    attached to multiple members appears once; edges are unique by
    ``(from, to, type)``.
    """
    nodes: list[dict[str, Any]] = []
    seen_node_ids: set[str] = set()
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[Any, Any, Any]] = set()
    primary_id = session_name
    primary_set = False
    for _member_sid, payload in per_member:
        for node in payload.get("nodes", []):
            nid = node.get("id")
            if nid is None or nid in seen_node_ids:
                continue
            seen_node_ids.add(nid)
            nodes.append(node)
        for edge in payload.get("edges", []):
            key = (edge.get("from"), edge.get("to"), edge.get("type"))
            if key in seen_edges:
                continue
            seen_edges.add(key)
            edges.append(edge)
        if payload.get("session_id") and not primary_set:
            primary_id = str(payload.get("session_id"))
            primary_set = True
    return {
        "session_name": session_name,
        "session_id": primary_id,
        "nodes": nodes,
        "edges": edges,
    }


def _token_fields(totals: dict[str, Any]) -> dict[str, Any]:
    tokens = totals.get("tokens") or {}
    return {f"{name}_tokens": tokens.get(name) for name in tokens}


def merge_summary(
    per_member: list[tuple[str, dict[str, Any]]], session_name: str
) -> dict[str, Any]:
    """Aggregate Overview statistics across cluster members.

    Counts and token totals are additive. Agent and classified-turn lists are
    unions, while hot turns are ranked by cost or token volume and limited to
    five. Session identity and configuration fields come from the first
    resolved member to keep one stable overview identity.
    """
    if not per_member:
        return {"session_name": session_name, "agents": [], "totals": {}}
    base = per_member[0][1]
    agents: list[str] = list(base.get("agents") or [])
    seen_agents = set(agents)
    totals_acc = {
        "turns": 0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cached_tokens": 0,
        "cost_usd": 0.0,
        "cost_seen": False,
        **dict.fromkeys(COST_NOTES, 0),
        "tool_calls": 0,
        "errors": 0,
        "compacts": 0,
        "forks": 0,
        "attached_agents": 0,
    }
    error_turns: list[int] = []
    compact_turns: list[int] = []
    hot_turns: list[dict[str, Any]] = []
    subagents, sides = no_usage(), no_usage()
    present = {name for _sid, part in per_member for name in part.get("present") or ()}
    left = [
        creature
        for _sid, part in per_member
        for creature in part.get("left") or ()
        if creature["name"] not in present
    ]
    for _member_sid, payload in per_member:
        for a in payload.get("agents") or []:
            if a not in seen_agents:
                seen_agents.add(a)
                agents.append(a)
        t = payload.get("totals") or {}
        for whole, part in ((subagents, "subagents"), (sides, "side_conversations")):
            used = t.get(part) or {}
            _add_usage(whole, _usage_from_event({**used, **_token_fields(used)}))
        totals_acc["turns"] += int(t.get("turns") or 0)
        tk = t.get("tokens") or {}
        totals_acc["prompt_tokens"] += int(tk.get("prompt") or 0)
        totals_acc["completion_tokens"] += int(tk.get("completion") or 0)
        totals_acc["cached_tokens"] += int(tk.get("cached") or 0)
        for note, value in cost_notes(t).items():
            totals_acc[note] += value
        c = t.get("cost_usd")
        if c is not None:
            try:
                totals_acc["cost_usd"] += float(c)
                totals_acc["cost_seen"] = True
            except (TypeError, ValueError):
                pass
        totals_acc["tool_calls"] += int(t.get("tool_calls") or 0)
        totals_acc["errors"] += int(t.get("errors") or 0)
        totals_acc["compacts"] += int(t.get("compacts") or 0)
        totals_acc["forks"] += int(t.get("forks") or 0)
        totals_acc["attached_agents"] += int(t.get("attached_agents") or 0)
        error_turns.extend(payload.get("error_turns") or [])
        compact_turns.extend(payload.get("compact_turns") or [])
        hot_turns.extend(payload.get("hot_turns") or [])

    def _hot_key(r: dict) -> tuple[bool, float]:
        cost = _as_float(r.get("cost_usd"))
        tokens = float(r.get("tokens_in") or 0) + float(r.get("tokens_out") or 0)
        return (cost is not None, tokens if cost is None else cost)

    hot_turns.sort(key=_hot_key, reverse=True)
    return {
        "session_name": session_name,
        "session_id": str(base.get("session_id") or session_name),
        "format_version": base.get("format_version"),
        "status": base.get("status"),
        "created_at": base.get("created_at"),
        "last_active": base.get("last_active"),
        "config_type": base.get("config_type"),
        "config_path": base.get("config_path"),
        "agents": agents,
        "lineage": base.get("lineage") or {},
        "totals": {
            "turns": totals_acc["turns"],
            "tokens": {
                "prompt": totals_acc["prompt_tokens"],
                "completion": totals_acc["completion_tokens"],
                "cached": totals_acc["cached_tokens"],
            },
            "cost_usd": totals_acc["cost_usd"] if totals_acc["cost_seen"] else None,
            **{note: totals_acc[note] for note in COST_NOTES},
            "subagents": usage_totals(subagents),
            "side_conversations": usage_totals(sides),
            "tool_calls": totals_acc["tool_calls"],
            "errors": totals_acc["errors"],
            "compacts": totals_acc["compacts"],
            "forks": totals_acc["forks"],
            "attached_agents": totals_acc["attached_agents"],
        },
        "present": sorted(present),
        "left": left,
        "hot_turns": hot_turns[:5],
        "error_turns": sorted(set(error_turns)),
        "compact_turns": sorted(set(compact_turns)),
    }


def merge_turns(
    per_member: list[tuple[str, dict[str, Any]]],
    session_name: str,
    *,
    limit: int,
    offset: int,
    from_turn: int | None,
    to_turn: int | None,
) -> dict[str, Any]:
    """One page of the aggregated turns of all members, each turn summed over them.

    Every member gives all of its turns: the page is cut here.
    """
    rows = sum_turns(
        row for _member_sid, payload in per_member for row in payload["turns"]
    )
    return {
        "session_name": session_name,
        "agent": None,
        "aggregate": True,
        "turns": rows[offset : offset + limit],
        "total": len(rows),
        "offset": offset,
        "limit": limit,
        "from_turn": from_turn,
        "to_turn": to_turn,
    }
