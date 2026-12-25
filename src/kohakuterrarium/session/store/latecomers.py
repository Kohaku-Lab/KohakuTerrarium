"""Leave creatures that joined a team after a fork was cut out of the fork."""

from collections.abc import Collection, Iterable, Mapping
from typing import Any

from kohakuterrarium.session.store.inherited.begun import BUDDED, BUDS_KEY
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY


def joins_with(event: Any) -> bool:
    """Whether a creature that joins a session writes this event, before all others."""
    if not isinstance(event, dict):
        return False
    if event.get("type") in (BUDDED, "activity:session_info"):
        return True
    hooks = event.get("hooks") if event.get("type") == "plugin_hook_timing" else None
    return any(one.get("hook") == "on_session_attach" for one in hooks or ())


def meta_without(meta: Mapping[str, Any], names: Collection[str]) -> dict[str, Any]:
    """The metadata of a session without the creatures recorded as ``names``.

    A team of which nobody would be left stays as it is.
    """
    out, graph = dict(meta), meta.get(MANIFEST_KEY)
    if not names:
        return out
    if left := [one for one in meta.get("agents") or () if one not in names]:
        out["agents"] = left
    if buds := out.get(BUDS_KEY):
        out[BUDS_KEY] = {bud: one for bud, one in buds.items() if bud not in names}
    if isinstance(graph, dict):
        gone = [one for one in graph.get("creatures") or () if one["name"] in names]
        if gone and len(gone) < len(graph["creatures"]):
            out[MANIFEST_KEY] = graph_without(graph, gone)
    return out


def graph_without(
    graph: Mapping[str, Any], gone: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    """The graph record without the creatures ``gone`` and the channels they made.

    ``gone`` may have creatures of other machines, which outputs can lead to as well.
    What a creature of ``gone`` created belongs to the creator above it.
    """
    left_by = {one["creature_id"]: one.get("parent_creature_id") for one in gone}
    called = {_called(one) for one in gone}
    kept = [one for one in graph["creatures"] if one["creature_id"] not in left_by]
    nowhere = {*left_by, *(called - {_called(one) for one in kept})}

    def above(creator: str | None) -> str | None:
        while creator in left_by:
            creator = left_by[creator]
        return creator

    channels = [
        one
        for one in graph["channels"]
        if not {one.get("creator"), one.get("creator_elsewhere")} & left_by.keys()
        and not (one.get("direct") and one["name"] in nowhere)
    ]
    names = {one["name"] for one in channels}
    return {
        **graph,
        "creatures": [
            {
                **one,
                "parent_creature_id": above(one.get("parent_creature_id")),
                "config_snapshot": _unwired(one["config_snapshot"], nowhere),
            }
            for one in kept
        ],
        "channels": channels,
        **{
            side: [
                edge
                for edge in graph[side]
                if edge[0] not in left_by and edge[1] in names
            ]
            for side in ("listen", "send")
        },
    }


def _called(creature: Mapping[str, Any]) -> str:
    return creature.get("display_name") or creature["name"]


def _unwired(config: dict[str, Any], targets: Collection[str]) -> dict[str, Any]:
    """``config`` without outputs that lead to one of ``targets``."""
    entries = config.get("output_wiring")
    if not isinstance(entries, (list, tuple)):
        return config
    left = [
        one
        for one in entries
        if (one.get("to") if isinstance(one, Mapping) else one) not in targets
    ]
    return config if len(left) == len(entries) else {**config, "output_wiring": left}


__all__ = ["graph_without", "joins_with", "meta_without"]
