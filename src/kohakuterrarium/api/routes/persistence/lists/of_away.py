"""What waits for the user on machines that are away, in the rows of the open sessions."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.studio.attach.asked_away import asked_away, graphs_away
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.multi_node.record import record_of


async def say_what_is_asked_away(
    service: Any, rows: list[dict[str, Any]], silent: Mapping[str, str]
) -> None:
    """Add the questions of creatures whose machine is away, each with it as ``away_at``.

    ``silent`` are the graphs of ``rows`` whose machine is connected and did not answer,
    each with it. What such a machine told in the row of a session that does not run is
    replaced; a stopped Drive is decided about only when the machine is there. What a part
    of a running team asks is in the row of the team alone.
    """
    graphs = graphs_away(service)
    if not graphs and not silent:
        return
    record, mirror = record_of(service), service.mirror
    saved = {normalize_session_stem(mirror.path_of(graph)): graph for graph in graphs}
    asked = {}
    for one in await asked_away(service, graphs, silent):
        asked.setdefault(one.graph_id, []).append(one.to_row())
    for row in rows:
        if row["is_live"]:
            known = {one["id"] for one in row["questions"]}
            team = record.team_of(service, row["runtime_id"])
            more = [one for graph in sorted(team) for one in asked.get(graph, ())]
            row["questions"] += [one for one in more if one["id"] not in known]
            continue
        if row["part_of"]:
            row["questions"] = []
            continue
        names = [row["saved_name"], *(part["name"] for part in row["parts"])]
        parts = {saved[name] for name in names if name in saved}
        if found := [one for graph in sorted(parts) for one in asked.get(graph, ())]:
            row["questions"] = found


__all__ = ["say_what_is_asked_away"]
