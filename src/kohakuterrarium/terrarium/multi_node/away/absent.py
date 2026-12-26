"""The creatures that a team misses, as they were known last.

Their machine cannot be asked now, or their session did not come back to it.
"""

from collections.abc import Collection, Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.llm.profiles.access import normalize_capabilities
from kohakuterrarium.terrarium.multi_node.away.returns import FailedReturn, Place
from kohakuterrarium.terrarium.multi_node.names import graph_homes
from kohakuterrarium.terrarium.multi_node.record import (
    HostRecord,
    Link,
    record_of,
    teams_changed,
)

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )
    from kohakuterrarium.terrarium.service.dto import CreatureInfo


def known_row(info: "CreatureInfo", node: str) -> dict[str, Any]:
    """The status of a creature on another machine, as that told last."""
    return {
        "creature_id": info.creature_id,
        "agent_id": info.creature_id,
        "name": info.name,
        "config_name": info.config_name,
        "graph_id": info.graph_id,
        "home_node": node,
        "running": info.is_running,
        "is_privileged": info.is_privileged,
        "parent_creature_id": info.parent_creature_id,
        "bud_of": info.bud_of,
        "listen_channels": list(info.listen_channels),
        "send_channels": list(info.send_channels),
        "model": info.model,
        "llm_name": info.llm_name,
        "token_usage": dict(info.token_usage),
        "context_tokens": info.context_tokens,
        "capabilities": normalize_capabilities(info.capabilities),
        "turn": info.turn,
        "guest": info.guest,
        "look": info.look,
        "screens": list(info.screens),
        "pwd": info.pwd,
    }


def absent_rows(
    service: "MultiNodeTerrariumService", graph_ids: Collection[str]
) -> list[dict[str, Any]]:
    """The creatures of these graphs whose machine is away or that did not come back.

    One whose machine is there again and brings it back just now is still away.
    ``away_since`` is when it left, in seconds since the epoch, 0 when that is not
    known. ``held`` is what it does to the creature once it is back (``stop``,
    ``kill`` or ``pause``), empty for nothing. Those that did not come back have
    ``return_failed`` instead, with the reason and when that is tried again.
    """
    record = record_of(service)
    failed = [
        {**known_row(info, node), "running": False, "held": "", "return_failed": told}
        for (node, graph_id), why in _missed(service).items()
        if graph_id in graph_ids
        for told in (why.told(),)
        for info in why.creatures
    ]
    coming = [
        {
            **_away_row(record, info, node),
            "away_since": record.returns.left.get(node, 0.0),
        }
        for (node, graph_id), creatures in _coming(service).items()
        if graph_id in graph_ids
        for info in creatures
    ]
    return [*failed, *coming] + [
        {**row, "away_since": record.left.get(row["home_node"], 0.0)}
        for row in _known(service, record.left)
        if row["graph_id"] in graph_ids
        and record.holder(row["creature_id"]) == row["home_node"]
    ]


def _missed(service: "MultiNodeTerrariumService") -> dict[Place, FailedReturn]:
    """The graphs that did not come back to a team that runs."""
    record = record_of(service)
    running = graph_homes(service).keys()
    return {
        place: why
        for place, why in list(record.returns.failed.items())
        if place in record.awaited
        and place[1] not in running
        and record.team_of(service, place[1]) & running
    }


def _coming(
    service: "MultiNodeTerrariumService",
) -> dict[Place, tuple["CreatureInfo", ...]]:
    """The graphs that a machine is bringing back to a team that runs."""
    record = record_of(service)
    running = graph_homes(service).keys()
    return {
        place: creatures
        for place, creatures in list(record.returns.had.items())
        if place[1] not in running and record.is_expected(place)
    }


def missed_creature(
    service: "MultiNodeTerrariumService", name: str, session_id: str
) -> tuple[Place, str] | None:
    """Where the one creature with that name or id ran that a team misses, and its id.

    So does one that its machine is just bringing back.
    """
    record = record_of(service)
    team, running = record.team_of(service, session_id), graph_homes(service).keys()
    failed = {place: why.creatures for place, why in _missed(service).items()}
    called = {
        (place, info.creature_id)
        for place, creatures in {**record.coming(), **failed}.items()
        if place[1] in team - running
        for info in creatures
        if name in (info.creature_id, info.name)
    }
    return called.pop() if len(called) == 1 else None


def not_removed(
    service: "MultiNodeTerrariumService",
    graph_id: str,
    creatures: Collection["CreatureInfo"],
    node: str,
) -> list["CreatureInfo"]:
    """Those of a graph's creatures that its machine does not have to remove yet."""
    gone = [
        note
        for note in record_of(service).removed_creatures.of([graph_id])
        if not note.is_hold and note.machine == node
    ]
    return [c for c in creatures if not any(note.is_it(c, node) for note in gone)]


def expect_back(
    service: "MultiNodeTerrariumService",
    graph_id: str,
    creatures: Collection["CreatureInfo"],
    node: str,
    beside: tuple[str, str],
) -> bool:
    """Know the graph of a team, from its saved session, whose machine was away.

    One whose machine is there again by now is brought back at once. ``beside`` is a
    part of the team that runs. False when all its ``creatures`` were removed, which its
    machine has yet to do.
    """
    record, place = record_of(service), (node, graph_id)
    left = not_removed(service, graph_id, creatures, node)
    if not left:
        return False
    if node not in record.listed:
        record.left.setdefault(node, 0.0)
        if graph_id not in record.away:
            record.expected.add(place)
        _enter(service, node, graph_id, left)
    elif graph_homes(service).get(graph_id) != node:
        record.awaited.add(place)
        record.returns.want(place, left)
    if graph_id not in record.team_of(service, beside[1]):
        record.links[frozenset({place, beside})] = 1
        teams_changed(service)
    return True


def know_away(
    service: "MultiNodeTerrariumService",
    node: str,
    since: float,
    process: str,
    sessions: Mapping[str, Collection["CreatureInfo"]],
    links: Mapping[Link, int],
) -> None:
    """Know a machine from before this host started, as if it had just gone away.

    ``sessions`` are the graphs that its ``process`` ran, each with its creatures, and
    ``links`` those of their teams.
    """
    record = record_of(service)
    if not sessions:
        return
    record.left[node] = since
    record.processes[node] = process
    record.unseen.add(node)
    for graph_id, creatures in sessions.items():
        left = not_removed(service, graph_id, creatures, node)
        _enter(service, node, graph_id, left)
    for link, refs in links.items():
        if any(end[0] == node and end[1] in sessions for end in link):
            record.links[link] = refs


def _enter(
    service: "MultiNodeTerrariumService",
    node: str,
    graph_id: str,
    creatures: Collection["CreatureInfo"],
) -> None:
    """Take a graph of a machine that is away into the record."""
    record = record_of(service)
    known = record.creatures.get(node, ())
    if not any(one.graph_id == graph_id for one in known):
        record.creatures[node] = (*known, *creatures)
        record.away[graph_id] = (node, graph_id)
    for one in creatures:
        record.away.setdefault(one.creature_id, (node, graph_id))
        place = (graph_id, node, one.creature_id)
        for called in (one.name, one.creature_id):
            record.names.setdefault(called, set()).add(place)


def _known(
    service: "MultiNodeTerrariumService", nodes: Collection[str]
) -> list[dict[str, Any]]:
    record = record_of(service)
    rows = []
    for node in sorted(nodes):
        for info in record.creatures.get(node, ()):
            if record.is_elsewhere(info.graph_id, node):
                continue
            rows.append(_away_row(record, info, node))
    return rows


def _away_row(record: "HostRecord", info: "CreatureInfo", node: str) -> dict[str, Any]:
    held = record.removed_creatures.held_back(info.graph_id)
    return {**known_row(info, node), "held": held.get(info.creature_id, "")}


def absent_graphs(
    service: "MultiNodeTerrariumService", silent: Collection[str]
) -> list[dict[str, Any]]:
    """The graphs of machines that are away or ``silent``, and those that did not come
    back to their team, as a graph snapshot has them.

    Which outputs their creatures are wired to is not known.
    """
    record = record_of(service)
    away = {graph for _node, graph in record.away.values()}
    places = {*_missed(service), *_coming(service)}
    rows = absent_rows(service, away | {graph for _node, graph in places})
    unheard = set(silent) - set(record.left)
    rows += [{**row, "silent": True} for row in _known(service, unheard)]
    graphs: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        graphs.setdefault((row["home_node"], row["graph_id"]), []).append(row)
    return [_graph(node, graph_id, rows) for (node, graph_id), rows in graphs.items()]


def _graph(node: str, graph_id: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    on = {c for r in rows for c in (*r["listen_channels"], *r["send_channels"])}
    kinds = ("away_since", "silent", "return_failed")
    absence = {key: rows[0][key] for key in kinds if key in rows[0]}
    return {
        "graph_id": graph_id,
        "node_id": node,
        "kind": "terrarium" if len(rows) > 1 else "creature",
        "name": "",
        "creatures": rows,
        "channels": [{"name": name, "type": "broadcast"} for name in sorted(on)],
        "output_edges": [],
        **absence,
    }


__all__ = [
    "absent_graphs",
    "absent_rows",
    "expect_back",
    "know_away",
    "known_row",
    "missed_creature",
    "not_removed",
]
