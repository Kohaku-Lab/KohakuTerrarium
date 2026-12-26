"""Make the graph record of an earlier moment out of the present one and its steps."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.session.store.events.discovery import is_agent
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.session.store.records.guests import guests_in
from kohakuterrarium.session.store.team.steps import (
    CONFIG_PREFIX,
    FIELDS,
    PARTS,
    SINCE_KEY,
    STEP_PREFIX,
    configs_named,
    shape_of,
    steps_of,
)
from kohakuterrarium.session.vault.io import key_text, read_prefix

_Shape = dict[str, dict[str, Any]]


@dataclass
class TeamThen:
    """The team of a session at ``moment``."""

    # Its graph record; the present one where nothing changed since, None without any.
    graph: dict[str, Any] | None
    # The rows of the state table that tell of the time before.
    rows: dict[str, Any] = field(default_factory=dict)
    # The creatures of other teams, which became one with this only later.
    apart: set[str] = field(default_factory=set)
    # Those of the team whose config is not known.
    unknown: set[str] = field(default_factory=set)
    # Everybody of whom the steps tell when they left.
    told: set[str] = field(default_factory=set)
    is_changed: bool = False
    # Whether the steps tell everything since ``moment``.
    is_known: bool = False

    @property
    def names(self) -> list[str]:
        """The record keys of its creatures, in the order they joined."""
        return [one["name"] for one in (self.graph or {}).get("creatures") or ()]

    def change_meta(self, meta: dict[str, Any]) -> None:
        """Have the metadata of a copy name this team instead of the present one."""
        if not self.is_changed or not self.names:
            return
        meta[MANIFEST_KEY] = self.graph
        meta["agents"] = self.names
        meta["config_type"] = "agent" if len(self.names) == 1 else "terrarium"
        # The manifest says it all, and these say how it is now.
        meta.pop("runtime_topology", None)
        there = {one["name"] for one in self.graph["channels"]}
        if renames := meta.get("channel_renames"):
            meta["channel_renames"] = [one for one in renames if one["new"] in there]


def team_then(
    source: Any, moment: float, who: str = "", at_event_id: int | None = None
) -> TeamThen:
    """The team that the session ``source`` had at ``moment`` (blocking).

    Where it was several teams that became one later, it is that of ``who``.
    ``at_event_id``, the event that ends the cut, says which of the changes in that very
    moment came before it. A change from before files were copied into this one names an
    event of another file, and counts as earlier.
    """
    copied_at = max(source.meta.get("merged_at") or 0, source.meta.get("split_at") or 0)
    present = source.meta.get(MANIFEST_KEY)
    present = dict(present) if isinstance(present, Mapping) else None
    rows = {
        key_text(key): row
        for prefix in (STEP_PREFIX, CONFIG_PREFIX)
        for key, row in read_prefix(source.state, prefix, what="step of a team")
    }
    steps = steps_of(rows.items())
    since = source.state.get(SINCE_KEY)
    known = {} if since is None else {SINCE_KEY: since}
    is_known = since is not None and since <= moment
    if not steps:
        return TeamThen(present, known, is_known=is_known)
    main = present["graph_id"] if present else steps[0][1]["graph"]
    graphs = {main: shape_of(present or {})}
    left: dict[str, Mapping[str, Any]] = {}
    head = steps[0][1]["before"][0]["head"]
    undone = 0
    for _key, step in steps:
        if step["ts"] < moment or (
            step["ts"] == moment
            and (
                at_event_id is None
                or step["ts"] < copied_at
                or step.get("event", 0) < at_event_id
            )
        ):
            break
        undone += 1
        if (after := graphs.pop(step["graph"], None)) is None:
            continue
        for before in step["before"]:
            graphs[before["graph"]] = _undo(after, before)
            for key, one in before["left"].items():
                left.setdefault(key, one)
        if step["graph"] == main:
            main = step["before"][0]["graph"]
    chosen = next((one for one, g in graphs.items() if who in g["creatures"]), main)
    team = graphs.pop(chosen)
    then = TeamThen(present, is_changed=undone > 0, is_known=is_known)
    then.apart = {key for one in graphs.values() for key in one["creatures"]}
    then.told = {
        key for _, step in steps for one in step["before"] for key in one["left"]
    }
    earlier = _of_line(steps[undone:], chosen)
    if then.is_changed:
        base = present or {**head, "revision": 0}
        then.graph = _record(base, team, left, rows, moment, then.unknown)
        then.graph["graph_id"] = chosen
    configs = configs_named([step for _, step in earlier]) & rows.keys()
    then.rows = {**dict(earlier), **{key: rows[key] for key in configs}, **known}
    return then


def _of_line(
    steps: Sequence[tuple[str, dict[str, Any]]], graph_id: str
) -> list[tuple[str, dict[str, Any]]]:
    """Those of ``steps``, the newest first, that led to the team ``graph_id``."""
    line, kept = {graph_id}, []
    for key, step in steps:
        if step["graph"] in line:
            kept.append((key, step))
            line |= {one["graph"] for one in step["before"]}
    return kept


def _undo(after: _Shape, before: Mapping[str, Any]) -> _Shape:
    """The team before one step, made of the one ``after`` it."""
    if before["whole"]:
        return {part: dict(map(tuple, before[part])) for part in PARTS}
    shape = {part: dict(after[part]) for part in PARTS}
    for part in PARTS:
        for key, was in before[part]:
            if was is None:
                shape[part].pop(key, None)
            elif key in before["left"] and part == "creatures":
                place = before["left"][key]["after"]
                shape[part] = _put_after(shape[part], place, key, was)
            else:
                shape[part][key] = was
    return shape


def _put_after(
    creatures: Mapping[str, Any], place: str | None, key: str, was: Any
) -> dict[str, Any]:
    rest = {name: one for name, one in creatures.items() if name != key}
    out = {} if place in rest else {key: was}
    for name, one in rest.items():
        out[name] = one
        if name == place:
            out[key] = was
    return out


def _record(
    present: Mapping[str, Any],
    team: _Shape,
    left: Mapping[str, Mapping[str, Any]],
    rows: Mapping[str, Any],
    moment: float,
    unknown: set[str],
) -> dict[str, Any]:
    """The graph record of ``team``; who has no config goes into ``unknown``."""
    known = {one["name"]: one for one in present.get("creatures") or ()}
    found: dict[str, dict[str, Any]] = {}
    for key in team["creatures"]:
        if key in known:
            found[key] = dict(known[key])
        elif isinstance(row := rows.get(_config_key(left.get(key))), Mapping):
            gone = {k: v for k, v in left[key].items() if k not in ("config", "after")}
            found[key] = {**gone, "parent_creature_id": None, **row}
        else:
            unknown.add(key)
    ids = {key: one["creature_id"] for key, one in found.items()}

    def nearest(key: str | None) -> str | None:
        """The id of a creature, or of the creator above one that is not known."""
        seen = set()
        while key is not None and key not in ids and key not in seen:
            seen.add(key)
            key = (team["creatures"].get(key) or {}).get("parent")
        return ids.get(key)

    creatures = []
    for key, one in found.items():
        told = team["creatures"][key]
        config = one["config_snapshot"] or {}
        outputs = _outputs(told["outputs"], ids)
        if outputs != list(config.get("output_wiring") or ()):
            config = {**config, "output_wiring": outputs}
        creatures.append(
            {
                **{k: v for k, v in one.items() if k not in FIELDS},
                **{k: told[k] for k in FIELDS if k in told},
                "parent_creature_id": nearest(told["parent"]),
                "config_snapshot": config,
            }
        )
    lines = {
        one["name"]: one.get("attendance") for one in present.get("channels") or ()
    }
    channels = [
        _channel(name, one, nearest(one["creator"]), lines.get(name), moment)
        for name, one in team["channels"].items()
    ]
    return {
        **present,
        "creatures": creatures,
        "channels": channels,
        **{
            side: [
                [ids[key], channel]
                for key, on in team[side].items()
                for channel in on or ()
                if key in ids and channel in team["channels"]
            ]
            for side in ("listen", "send")
        },
    }


def _config_key(left: Mapping[str, Any] | None) -> str:
    return f"{CONFIG_PREFIX}{left['config']}" if left else ""


def _outputs(told: Iterable[Any], ids: Mapping[str, str]) -> list[Any]:
    """Output wiring that names the creatures by the ids they have in the record."""
    out = []
    for one in told:
        if isinstance(one, Mapping) and "to_key" in one:
            if one["to_key"] not in ids:
                continue
            one = {k: v for k, v in one.items() if k != "to_key"} | {
                "to": ids[one["to_key"]]
            }
        out.append(one)
    return out


def _channel(
    name: str,
    told: Mapping[str, Any],
    creator: str | None,
    attendance: Iterable[Any] | None,
    moment: float,
) -> dict[str, Any]:
    """A channel with the lines of who had joined and left it by then."""
    lines = told.get("attendance", attendance)
    out = {"description": "", **told, "name": name, "creator": creator}
    out.pop("attendance", None)
    if lines is not None:
        out["attendance"] = [line for line in lines if line[2] <= moment]
    return out


def left_unsaid(
    source: Any,
    then: TeamThen,
    moment: float,
    wrote: Collection[str],
    behind: Collection[str],
) -> tuple[list[str], list[str]]:
    """Who worked in the session until ``moment`` and is not in ``then``, though nothing
    says that they had left: those who surely were there, and those who may have been.

    ``wrote`` has everybody with events until then, ``behind`` with later ones.
    """
    were, maybe = sorted(then.unknown), []
    since = source.state.get(SINCE_KEY)
    if not (then.names and behind) or (since is not None and moment >= since):
        return were, maybe
    head = source.joined.head
    explained = {head(name) for name in (*then.names, *then.told, *then.apart)}
    explained |= {str(one.get("name")) for one in guests_in(source.meta).values()}
    for name in wrote:
        if not is_agent(name) or name in explained or name in then.unknown:
            continue
        if name in behind:
            were.append(name)
        elif not _is_seen_leaving(then.graph, name):
            maybe.append(name)
    return were, maybe


def _is_seen_leaving(graph: Mapping[str, Any], name: str) -> bool:
    """Whether the last that a channel tells of ``name`` is that it left."""
    lines = [
        line
        for channel in graph.get("channels") or ()
        for line in channel.get("attendance") or ()
        if line[1] == name
    ]
    return bool(lines) and not max(lines, key=lambda line: line[2])[3]


__all__ = ["TeamThen", "left_unsaid", "team_then"]
