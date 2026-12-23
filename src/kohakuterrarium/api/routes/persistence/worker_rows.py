"""Whether the saved sessions of the workers still run, as their machines say."""

from typing import Any

from kohakuterrarium.session import run_state
from kohakuterrarium.studio.persistence.session_index.folding import PARTS, judge
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes


def judge_worker_rows(rows: list[dict[str, Any]], service: Any, mirror: Any) -> None:
    """Settle the ``stop_reason`` of listed sessions that were left as ``away``.

    A session a connected worker names is live; one it does not name ended without
    being stopped. ``mirror`` tells the file of each running session. A row of a team
    is settled by its parts.
    """
    every = [one for row in rows for one in (row, *(row.get(PARTS) or ()))]
    if mirror is None or not any(
        row.get("stop_reason") == run_state.STOP_AWAY for row in every
    ):
        return
    listed = record_of(service).listed
    running = {
        (node, normalize_session_stem(mirror.path_of(graph_id)))
        for graph_id, node in graph_homes(service).items()
    }
    for row in every:
        node = row.get("node_id")
        if row.get("stop_reason") == run_state.STOP_AWAY and node in listed:
            live = (node, row.get("name")) in running
            row["stop_reason"] = None if live else run_state.STOP_CRASH
    for row in rows:
        judge(row)


__all__ = ["judge_worker_rows"]
