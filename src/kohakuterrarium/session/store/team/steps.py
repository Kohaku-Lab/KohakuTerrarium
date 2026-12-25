"""One row for each change of a team, which says how the team was before it.

The graph record of a session holds its team as it is now. A row ``team_step:<time>:<graph>``
of the ``state`` table has what it takes to undo one change, by the record keys of the
creatures: these stay when a creature is renamed, or gets another id at a resume. The config
of a creature that left is in a row ``team_config:<digest>`` of its own.
"""

import hashlib
import json
import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from kohakuterrarium.session.store.events.discovery import is_agent
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY

STEP_PREFIX = "team_step:"
CONFIG_PREFIX = "team_config:"
# Since when the steps of a session tell everything; 0 for one that has them from its start.
SINCE_KEY = "team_steps_since"
# The graph records that the next step begins with, where the file has none: after a merge
# those of all sides, after a split that of the whole.
BEFORE_KEY = "team_before"
ROWS = (STEP_PREFIX, CONFIG_PREFIX, SINCE_KEY, BEFORE_KEY)

Graph = Mapping[str, Any]

# What a step tells of a creature, beside its creator and its outputs.
FIELDS = (
    "display_name",
    "is_privileged",
    "generation",
    "parent_elsewhere",
    "member_group",
)
# What the row of a config has.
OF_CONFIG = ("config_snapshot", "source_ref", "config_ref", "pwd")
_OF_CHANNEL = ("description", "direct", "closed", "creator_elsewhere")
_HEAD = ("kind", "version", "max_creatures")
PARTS = ("creatures", "channels", "listen", "send")


def keys_by_id(graph: Graph) -> dict[str, str]:
    """The record key of each creature of ``graph``, by every id it has or had."""
    return {
        one_id: one["name"]
        for one in graph.get("creatures") or ()
        for one_id in (*(one.get("former_ids") or ()), one["creature_id"])
    }


def outputs_by_key(config: Mapping[str, Any], keys: Mapping[str, str]) -> list[Any]:
    """The output wiring of ``config``, with the record key of who is named by an id."""
    return [
        (
            {k: v for k, v in one.items() if k != "to"} | {"to_key": keys[one["to"]]}
            if isinstance(one, Mapping) and one.get("to") in keys
            else one
        )
        for one in config.get("output_wiring") or ()
    ]


def shape_of(graph: Graph) -> dict[str, dict[str, Any]]:
    """Who and what is in ``graph`` and how it is connected, without configs."""
    keys = keys_by_id(graph)
    shape: dict[str, dict[str, Any]] = {part: {} for part in PARTS}
    for one in graph.get("creatures") or ():
        shape["creatures"][one["name"]] = {
            **_told(one, FIELDS),
            "parent": keys.get(one.get("parent_creature_id")),
            "outputs": outputs_by_key(one.get("config_snapshot") or {}, keys),
        }
    for one in graph.get("channels") or ():
        told = _told(one, _OF_CHANNEL)
        told.setdefault("closed", bool(one.get("direct")))
        shape["channels"][one["name"]] = {
            **told,
            "creator": keys.get(one.get("creator")),
        }
    for side in ("listen", "send"):
        for creature_id, channel in graph.get(side) or ():
            if creature_id in keys:
                shape[side].setdefault(keys[creature_id], []).append(channel)
        shape[side] = {key: sorted(on) for key, on in shape[side].items()}
    return shape


def _told(one: Mapping[str, Any], fields: Iterable[str]) -> dict[str, Any]:
    return {key: one[key] for key in fields if one.get(key) not in (None, "")}


def note_step(
    store: Any, graph_id: str, now: Graph | None, previous: Graph | None
) -> None:
    """Keep how the team was before it became ``now``, None when nobody is left.

    ``previous`` is the graph record until now, None for a file without one.
    """
    state = getattr(store, "state", None)
    if state is None:
        return
    waiting = state.get(BEFORE_KEY)
    if waiting is not None:
        before, since = waiting["graphs"], waiting["since"]
        state.delete(BEFORE_KEY)
    else:
        before = [] if previous is None else [previous]
        since = state.get(SINCE_KEY)
    at = ts = time.time()
    if since is None:
        since = at if before or not _is_whole_team(store, now) else 0.0
    if state.get(SINCE_KEY) != since:
        state[SINCE_KEY] = since
    if not before:
        return
    shape = shape_of(now or {})
    told = [_before(state, one, shape, whole=len(before) > 1) for one in before]
    if len(told) == 1 and told[0]["graph"] == graph_id and not _changes(told[0]):
        return
    while (key := f"{STEP_PREFIX}{at:017.6f}:{graph_id}") in state:
        at += 0.000001
    # The clock of Windows may stand still between an event and this: its id tells.
    event = getattr(store, "global_max_event_id", 0)
    state[key] = {"ts": ts, "event": event, "graph": graph_id, "before": told}


def _is_whole_team(store: Any, now: Graph | None) -> bool:
    """Whether everybody who ever wrote into the session is in ``now``."""
    names = {one["name"] for one in (now or {}).get("creatures") or ()}
    return names >= set(filter(is_agent, store.event_namespaces()))


def _changes(before: Mapping[str, Any]) -> bool:
    return any(before[part] for part in PARTS)


def _before(
    state: Any,
    graph: Graph,
    now: Mapping[str, Mapping[str, Any]],
    *,
    whole: bool,
) -> dict[str, Any]:
    """What is needed to make ``graph`` out of the team as it is ``now``, or ``whole``."""
    then, left, above = shape_of(graph), {}, None
    for one in graph.get("creatures") or ():
        if one["name"] not in now["creatures"]:
            left[one["name"]] = {
                **{k: v for k, v in one.items() if k not in (*FIELDS, *OF_CONFIG)},
                "config": _keep_config(state, one),
                "after": above,
            }
        above = one["name"]
    lines = {one["name"]: one.get("attendance") for one in graph.get("channels") or ()}
    for name, channel in then["channels"].items():
        if lines[name] is not None and (whole or name not in now["channels"]):
            channel["attendance"] = lines[name]
    return {
        "graph": graph["graph_id"],
        "head": _told(graph, _HEAD),
        "whole": whole,
        "left": left,
        **{
            part: [
                [key, then[part].get(key)]
                for key in dict.fromkeys((*then[part], *(() if whole else now[part])))
                if whole or then[part].get(key) != now[part].get(key)
            ]
            for part in PARTS
        },
    }


def _keep_config(state: Any, creature: Mapping[str, Any]) -> str:
    row = {key: creature.get(key) for key in OF_CONFIG}
    text = json.dumps(row, sort_keys=True, default=str, ensure_ascii=False)
    digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:24]
    if f"{CONFIG_PREFIX}{digest}" not in state:
        state[f"{CONFIG_PREFIX}{digest}"] = row
    return digest


def graph_before(
    stores: Iterable[Any], renames: Mapping[Any, Mapping[str, str]] | None = None
) -> dict[str, Any]:
    """What :data:`BEFORE_KEY` gets in a file that goes on for ``stores``.

    ``renames`` has the record keys that change in it, by store.
    """
    graphs, since = [], []
    for store in stores:
        waiting = store.state.get(BEFORE_KEY)
        raw = store.meta.get(MANIFEST_KEY)
        known = waiting["graphs"] if waiting else [raw] if raw else []
        changed = (renames or {}).get(store) or {}
        graphs += [renamed_graph(one, changed) for one in known]
        since.append(store.state.get(SINCE_KEY))
    whole = max(since, default=0.0) if None not in since else time.time()
    return {"graphs": graphs, "since": whole}


def renamed_graph(graph: Graph, renames: Mapping[str, str]) -> dict[str, Any]:
    """``graph`` with its creatures under other record keys."""
    creatures = [
        (
            {
                **one,
                "name": renames[one["name"]],
                "display_name": one.get("display_name") or one["name"],
            }
            if one["name"] in renames
            else one
        )
        for one in graph.get("creatures") or ()
    ]
    return {**graph, "creatures": creatures}


def renamed_step(step: Any, renames: Mapping[str, str]) -> Any:
    """A step for a file in which record keys have changed."""

    def key(name: Any) -> Any:
        return renames.get(name, name)

    def creature(name: str, told: Any) -> Any:
        if told is None:
            return None
        outputs = [
            (
                {**one, "to_key": key(one["to_key"])}
                if isinstance(one, Mapping) and "to_key" in one
                else one
            )
            for one in told["outputs"]
        ]
        shown = {"display_name": name} if name in renames else {}
        return {**shown, **told, "parent": key(told["parent"]), "outputs": outputs}

    if not renames or not isinstance(step, Mapping):
        return step
    before = []
    for one in step["before"]:
        creatures = [
            [key(name), creature(name, told)] for name, told in one["creatures"]
        ]
        channels = [
            [name, told and {**told, "creator": key(told["creator"])}]
            for name, told in one["channels"]
        ]
        edges = {
            side: [[key(name), on] for name, on in one[side]]
            for side in ("listen", "send")
        }
        left = {
            key(name): {**told, "name": key(name), "after": key(told["after"])}
            for name, told in one["left"].items()
        }
        before.append(
            {**one, "creatures": creatures, "channels": channels, "left": left, **edges}
        )
    return {**step, "before": before}


def steps_of(rows: Iterable[tuple[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """The steps among ``rows`` of the state table with their keys, the newest first."""
    found = [
        (key, row)
        for key, row in rows
        if key.startswith(STEP_PREFIX) and isinstance(row, dict)
    ]
    return sorted(found, key=lambda one: (one[1]["ts"], one[0]), reverse=True)


def is_team_row(key: str) -> bool:
    """Whether a row of the state table tells how the team was."""
    return key.startswith(ROWS)


def configs_named(steps: Sequence[Mapping[str, Any]]) -> set[str]:
    """The keys of the config rows that ``steps`` need."""
    return {
        f"{CONFIG_PREFIX}{told['config']}"
        for step in steps
        for one in step["before"]
        for told in one["left"].values()
    }


__all__ = [
    "BEFORE_KEY",
    "CONFIG_PREFIX",
    "FIELDS",
    "OF_CONFIG",
    "PARTS",
    "ROWS",
    "SINCE_KEY",
    "STEP_PREFIX",
    "configs_named",
    "graph_before",
    "is_team_row",
    "keys_by_id",
    "note_step",
    "outputs_by_key",
    "renamed_graph",
    "renamed_step",
    "shape_of",
    "steps_of",
]
