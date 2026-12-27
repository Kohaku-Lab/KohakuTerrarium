"""Versioned reconstruction manifests for live Terrarium graphs."""

from collections.abc import Iterable, Mapping
from dataclasses import asdict, astuple, dataclass, field, replace
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.attention import channel_block, members_called
from kohakuterrarium.core.config.judged import Judged
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.saved import saved_agent_config
from kohakuterrarium.core.config.secrets.fields import Place
from kohakuterrarium.core.config.secrets.home import filled_config
from kohakuterrarium.core.config.secrets.marks import put_back
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config
from kohakuterrarium.core.config.types import SpawnConfig
from kohakuterrarium.errors import (
    GraphManifestError,
    GraphManifestPersistenceError,
    GraphManifestVersionError,
    SessionNotResumableError,
)
from kohakuterrarium.session.machines.holder import NODE_KEY
from kohakuterrarium.session.moved import followed_meta
from kohakuterrarium.session.own.parts import add_seals, saved_fingerprints
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.team.steps import note_step
from kohakuterrarium.session.vault.io import read_values
from kohakuterrarium.terrarium.creature.naming import (
    first_name,
    is_renamed,
    record_key,
    saved_first_name,
)
from kohakuterrarium.terrarium.graph.ownership import parent_elsewhere
from kohakuterrarium.terrarium.graph.topology import (
    Attendance,
    ChannelInfo,
    GraphTopology,
    is_legacy_direct_channel,
)
from kohakuterrarium.utils.limits import limits_of

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

MANIFEST_KEY = "live_graph_manifest"
# The names of creatures that left the graph, by id.
LEFT_KEY = "left_creatures"
# The creatures whose tools ever worked at another computer: id -> what they are called.
ELSEWHERE_KEY = "worked_elsewhere"
MANIFEST_KIND = "kohakuterrarium.live_graph"
MANIFEST_VERSION = 1


@dataclass(frozen=True)
class ManifestCreature:
    """Declarative reconstruction data for one graph member."""

    creature_id: str
    # The record key; ``display_name`` is set when the creature is shown as another.
    name: str
    config_snapshot: dict[str, Any]
    source_ref: str | None
    pwd: str
    is_privileged: bool
    parent_creature_id: str | None
    config_name: str = ""
    config_ref: str | None = None
    member_group: str | None = None
    display_name: str | None = None
    # The name it was created with, when that is not the record key.
    created_name: str | None = None
    # Ids of earlier runs, which still address the creature in its session.
    former_ids: tuple[str, ...] = ()
    # Its place in the line of creators; None for a privileged one.
    generation: int | None = None
    # Its creator, when that one lives on another machine.
    parent_elsewhere: str | None = None
    # What it was given as Python objects, which a file cannot hold.
    injected_runtime: tuple[str, ...] = ()
    # What it still had to be given before it may work (``creature.settling``).
    unsettled: dict[str, Any] | None = None
    # The id of its picture.
    look: str | None = None
    # How many entries its output log keeps; None without one.
    output_log_size: int | None = None
    # Whether it listens to every channel to follow the team.
    follows_team: bool = False
    # Channel -> when it stopped to listen there; it knows what was said before.
    left_channels: dict[str, float] = field(default_factory=dict)

    def unpack_config(self) -> AgentConfig:
        """The agent config stored in this record, with its secrets (blocking)."""
        return saved_agent_config(self.filled_config()[0])

    def filled_config(self) -> tuple[dict[str, Any], dict[Place, str]]:
        """The stored config with its secrets, and the marks of those that are
        nowhere (blocking)."""
        return filled_config(self.config_snapshot, self.config_ref)


@dataclass(frozen=True)
class ManifestChannel:
    """A channel declaration, including channels with no edges."""

    name: str
    description: str = ""
    direct: bool = False
    creator: str | None = None
    closed: bool = False
    # Its creator, when that one lives on another machine.
    creator_elsewhere: str | None = None
    attendance: tuple[Attendance, ...] | None = None
    attention: dict[str, Any] | None = None


@dataclass(frozen=True)
class GraphManifest:
    """Canonical complete reconstruction document for one live graph."""

    graph_id: str
    creatures: tuple[ManifestCreature, ...]
    channels: tuple[ManifestChannel, ...]
    listen: tuple[tuple[str, str], ...]
    send: tuple[tuple[str, str], ...]
    revision: int = 0
    max_creatures: int = 0
    kind: str = MANIFEST_KIND
    version: int = MANIFEST_VERSION


CreatureManifest = ManifestCreature
ChannelManifest = ManifestChannel


def _error(message: str, field: str) -> GraphManifestError:
    return GraphManifestError(
        f"Invalid live-graph manifest {field}: {message}", field=field
    )


def _mapping(value: object, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise _error(f"expected a mapping, got {type(value).__name__}", field)
    return value


def _required(data: Mapping[str, Any], field: str) -> Any:
    if field not in data:
        raise _error("field is required", field)
    return data[field]


def _string(value: object, field: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value):
        qualifier = "a string" if allow_empty else "a non-empty string"
        raise _error(f"expected {qualifier}", field)
    return value


def _optional_string(value: object, field: str) -> str | None:
    if value is None:
        return None
    return _string(value, field)


def _optional_bool(data: Mapping[str, Any], key: str, prefix: str) -> bool | None:
    value = data.get(key)
    if value is not None and type(value) is not bool:
        raise _error("expected a boolean", f"{prefix}.{key}")
    return value


def _optional_count(value: object, field: str) -> int | None:
    if value is None or (type(value) is int and value >= 0):
        return value
    raise _error("expected a non-negative integer", field)


def _times(value: object, field: str) -> dict[str, float]:
    times = dict(_mapping({} if value is None else value, field))
    if any(type(ts) not in (int, float) for ts in times.values()):
        raise _error("expected times", field)
    return times


def _parse_creature(value: object, index: int, are_read: bool) -> ManifestCreature:
    prefix = f"creatures[{index}]"
    data = _mapping(value, prefix)
    snapshot = _mapping(_required(data, "config_snapshot"), f"{prefix}.config_snapshot")
    packed = dict(snapshot)
    if not are_read:
        try:
            unpack_agent_config(packed)
        except Exception as exc:
            raise _error(str(exc), f"{prefix}.config_snapshot") from exc

    privileged = _required(data, "is_privileged")
    if not isinstance(privileged, bool):
        raise _error("expected a boolean", f"{prefix}.is_privileged")
    former_ids = data.get("former_ids") or ()
    if not isinstance(former_ids, (list, tuple)):
        raise _error("expected an array", f"{prefix}.former_ids")
    injected = data.get("injected_runtime") or ()
    if not isinstance(injected, (list, tuple)):
        raise _error("expected an array", f"{prefix}.injected_runtime")
    unsettled = data.get("unsettled")
    if unsettled is not None:
        unsettled = dict(_mapping(unsettled, f"{prefix}.unsettled"))

    return ManifestCreature(
        creature_id=_string(_required(data, "creature_id"), f"{prefix}.creature_id"),
        name=_string(_required(data, "name"), f"{prefix}.name"),
        config_snapshot=packed,
        source_ref=_optional_string(data.get("source_ref"), f"{prefix}.source_ref"),
        config_name=_string(
            data.get("config_name") or packed.get("name") or data.get("name", ""),
            f"{prefix}.config_name",
        ),
        config_ref=_optional_string(
            data.get("config_ref") or data.get("source_ref"), f"{prefix}.config_ref"
        ),
        pwd=_string(_required(data, "pwd"), f"{prefix}.pwd"),
        is_privileged=privileged,
        parent_creature_id=_optional_string(
            data.get("parent_creature_id"), f"{prefix}.parent_creature_id"
        ),
        member_group=_optional_string(
            data.get("member_group"), f"{prefix}.member_group"
        ),
        display_name=_optional_string(
            data.get("display_name"), f"{prefix}.display_name"
        ),
        created_name=_optional_string(
            data.get("created_name"), f"{prefix}.created_name"
        ),
        former_ids=tuple(
            _string(value, f"{prefix}.former_ids") for value in former_ids
        ),
        generation=_optional_count(data.get("generation"), f"{prefix}.generation"),
        parent_elsewhere=_optional_string(
            data.get("parent_elsewhere"), f"{prefix}.parent_elsewhere"
        ),
        injected_runtime=tuple(
            _string(value, f"{prefix}.injected_runtime") for value in injected
        ),
        unsettled=unsettled,
        look=_optional_string(data.get("look"), f"{prefix}.look"),
        output_log_size=_optional_count(
            data.get("output_log_size"), f"{prefix}.output_log_size"
        ),
        follows_team=data.get("follows_team") is True,
        left_channels=_times(data.get("left_channels"), f"{prefix}.left_channels"),
    )


def _parse_attendance(value: object, field: str) -> tuple[Attendance, ...] | None:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        raise _error("expected an array", field)
    lines = []
    for line in value:
        if not isinstance(line, (list, tuple)) or len(line) != 4:
            raise _error("expected [creature_id, name, ts, joined]", field)
        creature_id, name, ts, joined = line
        if isinstance(ts, bool) or not isinstance(ts, (int, float)):
            raise _error("expected a time", field)
        lines.append(
            Attendance(
                _string(creature_id, field), _string(name, field), ts, bool(joined)
            )
        )
    return tuple(lines)


def _parse_channel(
    value: object, index: int, creature_names: set[str]
) -> ManifestChannel:
    prefix = f"channels[{index}]"
    data = _mapping(value, prefix)
    name = _string(_required(data, "name"), f"{prefix}.name")
    description = _string(
        data.get("description", ""), f"{prefix}.description", allow_empty=True
    )
    if "direct" in data:
        direct = data["direct"]
        if type(direct) is not bool:
            raise _error("expected a boolean", f"{prefix}.direct")
    else:
        direct = is_legacy_direct_channel(name, description, creature_names)
    closed = _optional_bool(data, "closed", prefix)
    return ManifestChannel(
        name=name,
        description=description,
        direct=direct,
        creator=_optional_string(data.get("creator"), f"{prefix}.creator"),
        closed=direct if closed is None else closed,
        creator_elsewhere=_optional_string(
            data.get("creator_elsewhere"), f"{prefix}.creator_elsewhere"
        ),
        attendance=_parse_attendance(data.get("attendance"), f"{prefix}.attendance"),
        attention=channel_block(data.get("attention")),
    )


def _channel_dict(channel: ManifestChannel) -> dict[str, Any]:
    out: dict[str, Any] = {"name": channel.name, "description": channel.description}
    if channel.direct:
        out["direct"] = True
    if channel.creator is not None:
        out["creator"] = channel.creator
    if channel.closed != channel.direct:
        out["closed"] = channel.closed
    if channel.creator_elsewhere is not None:
        out["creator_elsewhere"] = channel.creator_elsewhere
    if channel.attendance is not None:
        out["attendance"] = [list(astuple(line)) for line in channel.attendance]
    if channel.attention:
        out["attention"] = channel.attention
    return out


def _creature_dict(creature: ManifestCreature) -> dict[str, Any]:
    out: dict[str, Any] = {
        "creature_id": creature.creature_id,
        "name": creature.name,
        "config_snapshot": creature.config_snapshot,
        "source_ref": creature.source_ref,
        "config_name": creature.config_name,
        "config_ref": creature.config_ref,
        "pwd": creature.pwd,
        "is_privileged": creature.is_privileged,
        "parent_creature_id": creature.parent_creature_id,
    }
    if creature.member_group is not None:
        out["member_group"] = creature.member_group
    if creature.display_name is not None:
        out["display_name"] = creature.display_name
    if creature.created_name is not None:
        out["created_name"] = creature.created_name
    if creature.former_ids:
        out["former_ids"] = list(creature.former_ids)
    if creature.generation is not None:
        out["generation"] = creature.generation
    if creature.parent_elsewhere is not None:
        out["parent_elsewhere"] = creature.parent_elsewhere
    if creature.injected_runtime:
        out["injected_runtime"] = list(creature.injected_runtime)
    if creature.unsettled is not None:
        out["unsettled"] = creature.unsettled
    if creature.look is not None:
        out["look"] = creature.look
    if creature.output_log_size is not None:
        out["output_log_size"] = creature.output_log_size
    if creature.follows_team:
        out["follows_team"] = True
    if creature.left_channels:
        out["left_channels"] = creature.left_channels
    return out


def _parse_edge(value: object, index: int, field: str) -> tuple[str, str]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise _error("expected [creature_id, channel_name]", f"{field}[{index}]")
    return (
        _string(value[0], f"{field}[{index}][0]"),
        _string(value[1], f"{field}[{index}][1]"),
    )


def _parse_sequence(data: Mapping[str, Any], field: str) -> list[Any]:
    value = _required(data, field)
    if not isinstance(value, (list, tuple)):
        raise _error("expected an array", field)
    return list(value)


def _ensure_unique(values: list[str], field: str) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise _error(f"duplicate value {value!r}", field)
        seen.add(value)


def _validate_parents(creatures: tuple[ManifestCreature, ...]) -> None:
    parent_by_id = {c.creature_id: c.parent_creature_id for c in creatures}
    for creature_id, parent_id in parent_by_id.items():
        if parent_id is None:
            continue
        if parent_id == creature_id:
            raise _error("a creature cannot be its own parent", "parent_creature_id")
        if parent_id not in parent_by_id:
            raise _error(
                f"creature {creature_id!r} references missing parent {parent_id!r}",
                "parent_creature_id",
            )

    for start_id in parent_by_id:
        visited: set[str] = set()
        current: str | None = start_id
        while current is not None:
            if current in visited:
                raise _error(
                    f"parent cycle includes creature {current!r}",
                    "parent_creature_id",
                )
            visited.add(current)
            current = parent_by_id[current]


def _validate_edges(
    edges: tuple[tuple[str, str], ...],
    field: str,
    creature_ids: set[str],
    channel_names: set[str],
) -> None:
    _ensure_unique(
        [f"{creature_id}\0{channel}" for creature_id, channel in edges], field
    )
    for creature_id, channel in edges:
        if creature_id not in creature_ids:
            raise _error(f"unknown creature {creature_id!r}", field)
        if channel not in channel_names:
            raise _error(f"unknown channel {channel!r}", field)


def parse_manifest(raw: object, *, configs_are_read: bool = False) -> GraphManifest:
    """Validate raw metadata; creatures keep their order, the rest is sorted.

    ``configs_are_read``: whether every config can be unpacked is known, or not asked.
    """
    data = _mapping(raw, "root")
    kind = _required(data, "kind")
    if kind != MANIFEST_KIND:
        raise _error(f"unsupported kind {kind!r}", "kind")

    version = _required(data, "version")
    if type(version) is not int or version != MANIFEST_VERSION:
        raise GraphManifestVersionError(version)

    revision = _required(data, "revision")
    if type(revision) is not int or revision < 0:
        raise _error("expected a non-negative integer", "revision")

    creature_values = _parse_sequence(data, "creatures")
    if not creature_values:
        raise _error("at least one creature is required", "creatures")
    creatures = tuple(
        _parse_creature(value, index, configs_are_read)
        for index, value in enumerate(creature_values)
    )
    max_creatures = data.get("max_creatures", 0)
    if type(max_creatures) is not int or max_creatures < 0:
        raise _error("expected a non-negative integer", "max_creatures")
    creature_names = {creature.name for creature in creatures}
    channels = tuple(
        sorted(
            (
                _parse_channel(value, index, creature_names)
                for index, value in enumerate(_parse_sequence(data, "channels"))
            ),
            key=lambda channel: channel.name,
        )
    )
    listen = tuple(
        sorted(
            _parse_edge(value, index, "listen")
            for index, value in enumerate(_parse_sequence(data, "listen"))
        )
    )
    send = tuple(
        sorted(
            _parse_edge(value, index, "send")
            for index, value in enumerate(_parse_sequence(data, "send"))
        )
    )

    creature_ids = [creature.creature_id for creature in creatures]
    _ensure_unique(creature_ids, "creatures.creature_id")
    _ensure_unique([creature.name for creature in creatures], "creatures.name")
    channel_names = [channel.name for channel in channels]
    _ensure_unique(channel_names, "channels.name")
    _validate_parents(creatures)
    for channel in channels:
        if channel.creator is not None and channel.creator not in creature_ids:
            raise _error(f"unknown creature {channel.creator!r}", "channels.creator")
    _validate_edges(listen, "listen", set(creature_ids), set(channel_names))
    _validate_edges(send, "send", set(creature_ids), set(channel_names))

    return GraphManifest(
        kind=MANIFEST_KIND,
        version=MANIFEST_VERSION,
        revision=revision,
        max_creatures=max_creatures,
        graph_id=_string(_required(data, "graph_id"), "graph_id"),
        creatures=creatures,
        channels=channels,
        listen=listen,
        send=send,
    )


def manifest_to_dict(manifest: GraphManifest) -> dict[str, Any]:
    """Serialize a manifest to canonical primitive metadata."""
    return _as_dict(parse_manifest(_as_dict(manifest)))


def _as_dict(manifest: GraphManifest) -> dict[str, Any]:
    return {
        "kind": manifest.kind,
        "version": manifest.version,
        "revision": manifest.revision,
        "graph_id": manifest.graph_id,
        "creatures": [_creature_dict(creature) for creature in manifest.creatures],
        "channels": [_channel_dict(channel) for channel in manifest.channels],
        "listen": [list(edge) for edge in manifest.listen],
        "send": [list(edge) for edge in manifest.send],
        **({"max_creatures": manifest.max_creatures} if manifest.max_creatures else {}),
    }


def _unpacks(snapshot: dict[str, Any]) -> bool:
    unpack_agent_config(snapshot)
    return True


# Raises what :func:`unpack_agent_config` raises for a config it cannot unpack.
_is_whole = Judged(_unpacks)


def capture_config(creature: Any) -> dict[str, Any]:
    """The config that builds ``creature`` as it is now."""
    snapshot = getattr(creature, "config_snapshot", None)
    if not isinstance(snapshot, dict):
        raise SessionNotResumableError(
            f"Creature {creature.name!r} ({creature.creature_id}) has no "
            "declarative AgentConfig reconstruction provenance"
        )
    agent = getattr(creature, "agent", None)
    config = getattr(agent, "config", None)
    if isinstance(config, AgentConfig):
        snapshot = pack_agent_config(config)
        selector = getattr(agent, "_llm_spec", None)
        if isinstance(selector, str) and selector.strip():
            snapshot["llm_profile"] = selector.strip()
            snapshot["llm_is_picked"] = True
        stable_name = getattr(creature, "config_name", "")
        if stable_name:
            snapshot["name"] = stable_name
        limits = getattr(creature, "spawn", None)
        if isinstance(limits, SpawnConfig):
            snapshot["spawn"] = asdict(limits)
        missing = getattr(agent, "missing_keys", None)
        if missing is not None:
            snapshot = put_back(snapshot, missing.marks)
        left_out = getattr(agent, "left_out", None)
        if left_out is not None:
            snapshot = left_out.saved_config(snapshot)
        creature.config_snapshot = snapshot
    try:
        _is_whole(snapshot)
    except Exception as exc:
        raise SessionNotResumableError(
            f"Creature {creature.name!r} ({creature.creature_id}) has invalid "
            f"AgentConfig reconstruction provenance: {exc}"
        ) from exc
    return dict(snapshot)


def saved_generations(creatures: Iterable[ManifestCreature]) -> dict[str, int]:
    """Each creature's generation; counted from its creators when not recorded."""
    known = {item.creature_id: item for item in creatures}
    found: dict[str, int] = {}
    for cid in known:
        line: list[ManifestCreature] = []
        current = known.get(cid)
        while current and current.creature_id not in found and current not in line:
            line.append(current)
            current = known.get(current.parent_creature_id or "")
        above = found.get(current.creature_id, 0) if current else 0
        for item in reversed(line):
            above = 0 if item.is_privileged else item.generation or above + 1
            found[item.creature_id] = above
    return found


def capture_manifest(
    engine: "Terrarium", graph_id: str, *, revision: int = 0
) -> GraphManifest:
    """Capture a complete canonical manifest from one live engine graph."""
    graph = engine.get_graph(graph_id)
    creatures: list[dict[str, Any]] = []
    residents = graph.resident_ids
    for creature_id in residents:
        creature = engine.get_creature(creature_id)
        build_pwd = getattr(creature, "build_pwd", "")
        if not isinstance(build_pwd, str) or not build_pwd:
            raise SessionNotResumableError(
                f"Creature {creature.name!r} ({creature_id}) has no effective "
                "build working directory provenance"
            )
        parent_id = creature.parent_creature_id
        if parent_id not in residents:
            parent_id = None
        snapshot = capture_config(creature)
        left_out = getattr(getattr(creature, "agent", None), "left_out", None)
        creatures.append(
            {
                "creature_id": creature_id,
                "name": record_key(creature),
                "display_name": creature.name if is_renamed(creature) else None,
                "created_name": _saved_created_name(creature),
                "config_snapshot": snapshot,
                "source_ref": getattr(creature, "source_ref", None),
                "config_name": getattr(creature, "config_name", "")
                or str(snapshot.get("name", "")),
                "config_ref": getattr(creature, "config_ref", None)
                or getattr(creature, "source_ref", None),
                "pwd": left_out.folder(build_pwd) if left_out else build_pwd,
                "is_privileged": creature.is_privileged,
                "parent_creature_id": parent_id,
                "member_group": graph.member_groups.get(creature_id),
                "former_ids": list(getattr(creature, "former_ids", ())),
                "generation": (None if creature.is_privileged else creature.generation),
                "parent_elsewhere": parent_elsewhere(engine, creature),
                "injected_runtime": list(getattr(creature, "injected_runtime", ())),
                "unsettled": getattr(creature, "unsettled", None),
                "look": getattr(creature, "look", "") or None,
                "follows_team": getattr(creature, "follows_team", False),
                "left_channels": dict(getattr(creature, "left_channels", ())),
                "output_log_size": getattr(
                    getattr(creature, "output_log", None), "max_entries", None
                ),
            }
        )

    raw = {
        "kind": MANIFEST_KIND,
        "version": MANIFEST_VERSION,
        "revision": revision,
        "max_creatures": graph.max_creatures,
        "graph_id": graph_id,
        "creatures": creatures,
        "channels": [
            _channel_dict(_saved_channel(channel, graph))
            for channel in graph.channels.values()
        ],
        "listen": [
            [creature_id, channel]
            for creature_id, channels in graph.listen_edges.items()
            if creature_id not in graph.guests
            for channel in channels
        ],
        "send": [
            [creature_id, channel]
            for creature_id, channels in graph.send_edges.items()
            if creature_id not in graph.guests
            for channel in channels
        ],
    }
    return parse_manifest(raw, configs_are_read=True)


def _saved_channel(channel: ChannelInfo, graph: GraphTopology) -> ManifestChannel:
    """A channel as it is saved; a guest that made it is not resumed."""
    creator, here = channel.creator, graph.resident_ids
    return ManifestChannel(
        name=channel.name,
        description=channel.description,
        direct=channel.direct,
        creator=creator if creator in here else None,
        closed=channel.closed,
        creator_elsewhere=creator if creator not in graph.creature_ids else None,
        attendance=channel.attendance,
        attention=channel.attention,
    )


def _store_path(store: Any) -> str:
    return str(getattr(store, "_path", "<session>"))


def _stored_manifest(store: Any) -> Mapping[str, Any]:
    """The part of the store's metadata that holds the manifest."""
    if isinstance(store, SessionStore):
        keys = [MANIFEST_KEY, NODE_KEY]
        rows = read_values(store.meta, keys, what="meta key")
        return followed_meta(store.joined.meta(dict(rows)))
    return store.load_meta() if hasattr(store, "load_meta") else store.meta


def _raw_from_store(store: Any) -> tuple[bool, object]:
    try:
        meta = _stored_manifest(store)
        # A stored None is the checkpoint tombstone ("manifest invalidated,
        # fall back to legacy resume"), not a manifest.
        if MANIFEST_KEY not in meta or meta[MANIFEST_KEY] is None:
            return False, None
        return True, meta[MANIFEST_KEY]
    except Exception as exc:
        raise GraphManifestPersistenceError(
            f"Failed to read live-graph manifest from {_store_path(store)}: {exc}"
        ) from exc


def unpack_creature_config(creature: ManifestCreature) -> AgentConfig:
    """One manifest creature's config as it is saved: with marks for its secrets."""
    return saved_agent_config(creature.config_snapshot)


def load_manifest(
    store: "SessionStore", *, configs_are_read: bool = False
) -> GraphManifest | None:
    """Load and validate a store manifest, or return None when it is absent."""
    present, raw = _raw_from_store(store)
    if not present:
        return None
    return parse_manifest(raw, configs_are_read=configs_are_read)


def with_creature_ids(
    manifest: GraphManifest,
    ids: Mapping[str, str],
    names: Mapping[str, str] = MappingProxyType({}),
) -> GraphManifest:
    """The same graph with each saved creature id replaced by ``ids[saved id]``.

    Records stay under the creatures' names. Output wiring that says a replaced
    id follows it, unless the id is also what its creature is called; ``names`` says
    that of creatures in ``ids`` that are not in this graph.
    """
    changed = {old: new for old, new in ids.items() if old != new}
    if not changed:
        return manifest
    shown = dict(names)
    shown |= {c.creature_id: c.display_name or c.name for c in manifest.creatures}
    wired = {old: new for old, new in changed.items() if shown[old] != old}
    return replace(
        manifest,
        creatures=tuple(
            replace(
                item,
                creature_id=ids[item.creature_id],
                parent_creature_id=ids.get(item.parent_creature_id),
                config_snapshot=_rewire(item.config_snapshot, wired),
                former_ids=tuple(
                    old
                    for old in dict.fromkeys((*item.former_ids, item.creature_id))
                    if old != ids[item.creature_id]
                ),
            )
            for item in manifest.creatures
        ),
        channels=tuple(
            replace(
                item,
                creator=ids.get(item.creator),
                attendance=item.attendance
                and tuple(
                    replace(
                        line, creature_id=ids.get(line.creature_id, line.creature_id)
                    )
                    for line in item.attendance
                ),
                attention=members_called(item.attention, ids),
            )
            for item in manifest.channels
        ),
        listen=tuple((ids[cid], channel) for cid, channel in manifest.listen),
        send=tuple((ids[cid], channel) for cid, channel in manifest.send),
    )


def _rewire(snapshot: dict[str, Any], ids: Mapping[str, str]) -> dict[str, Any]:
    entries = snapshot.get("output_wiring")
    if not ids or not isinstance(entries, (list, tuple)):
        return snapshot
    return {
        **snapshot,
        "output_wiring": [
            (
                {**entry, "to": ids.get(entry.get("to"), entry.get("to"))}
                if isinstance(entry, Mapping)
                else entry
            )
            for entry in entries
        ],
    }


def _saved_created_name(creature: Any) -> str | None:
    """The first name, when the record key does not already say it."""
    first = first_name(creature)
    return None if first == record_key(creature) else first


def _shown_as(item: ManifestCreature, name: str) -> ManifestCreature:
    first = saved_first_name(item)
    return replace(
        item,
        display_name=None if name == item.name else name,
        created_name=None if first == item.name else first,
    )


def save_display_name(store: "SessionStore", creature_id: str, name: str) -> None:
    """Record what one saved creature is shown as, leaving the rest as it is."""
    manifest = load_manifest(store)
    if manifest is None:
        return
    creatures = tuple(
        (_shown_as(item, name) if item.creature_id == creature_id else item)
        for item in manifest.creatures
    )
    renamed = replace(manifest, creatures=creatures)
    note_step(store, manifest.graph_id, _as_dict(renamed), _as_dict(manifest))
    save_manifest(store, renamed)


def save_manifest(store: "SessionStore", manifest: GraphManifest) -> None:
    """Validate and atomically assign one complete manifest metadata value."""
    _save(store, manifest_to_dict(manifest))


def _save(store: "SessionStore", payload: dict[str, Any]) -> None:
    try:
        store.meta[MANIFEST_KEY] = payload
        flush = getattr(store, "flush_or_hold", None)
        if flush is not None:
            flush()
    except Exception as exc:
        raise GraphManifestPersistenceError(
            f"Failed to save live-graph manifest to {_store_path(store)}: {exc}"
        ) from exc


def checkpoint_graph(engine: "Terrarium", graph_id: str) -> GraphManifest | None:
    """Capture and save the next manifest revision for a persisted graph."""
    store = engine._session_stores.get(graph_id)
    if store is None:
        return None
    previous = load_manifest(store, configs_are_read=True)
    revision = previous.revision + 1 if previous is not None else 1
    manifest = capture_manifest(engine, graph_id, revision=revision)
    if previous is not None:
        remember_left(store, previous, manifest)
    remember_elsewhere(store, manifest)
    before = None if previous is None else _as_dict(previous)
    payload = _as_dict(manifest)
    note_step(store, graph_id, payload, before)
    _seal_live(engine, store, manifest)
    _save(store, payload)
    return manifest


def drop_manifest(store: "SessionStore", graph_id: str) -> None:
    """Take the graph record of a graph without creatures out of its session."""
    previous = store.meta.get(MANIFEST_KEY)
    if isinstance(previous, Mapping):
        note_step(store, graph_id, None, previous)
    store.meta[MANIFEST_KEY] = None


def _seal_live(
    engine: "Terrarium", store: "SessionStore", manifest: GraphManifest
) -> None:
    """Have the session say of all that its creatures run now that it is known here."""
    # Most creatures of a team run the same: each part is sealed once.
    found: dict[bool, dict[str, None]] = {}
    for item in manifest.creatures:
        agent = getattr(engine.get_creature(item.creature_id), "agent", None)
        left = getattr(agent, "left_out", None)
        out = left.fingerprints if left is not None else frozenset()
        own = found.setdefault(limits_of(agent) is not None, {})
        names = saved_fingerprints(item.config_snapshot, item.pwd)
        own.update(dict.fromkeys(name for name in names if name not in out))
    for limited, fingerprints in found.items():
        add_seals(store, fingerprints, limited=limited)


def remember_left(
    store: "SessionStore", before: GraphManifest, now: GraphManifest
) -> None:
    """Keep the names of the creatures that are no longer in the graph."""
    there = {one.creature_id for one in now.creatures}
    left = {
        one.creature_id: one.display_name or one.name
        for one in before.creatures
        if one.creature_id not in there
    }
    if left:
        store.meta[LEFT_KEY] = {**(store.meta.get(LEFT_KEY) or {}), **left}


def names_of(creature: ManifestCreature) -> set[str]:
    """Everything a client may call a saved creature by."""
    own = (creature.creature_id, creature.name)
    also = (creature.display_name, creature.created_name, *creature.former_ids)
    return {name for name in (*own, *also) if name}


def remember_elsewhere(store: "SessionStore", now: GraphManifest) -> None:
    """Keep who worked at another computer: a path they named may be one of there."""
    known = store.meta.get(ELSEWHERE_KEY) or {}
    ids = {*known, *(name for names in known.values() for name in names)}
    found = {}
    for one in now.creatures:
        called = names_of(one)
        if (one.config_snapshot or {}).get("works_at") or called & ids:
            found[one.creature_id] = sorted({*known.get(one.creature_id, ()), *called})
    if found and {**known, **found} != known:
        store.meta[ELSEWHERE_KEY] = {**known, **found}


__all__ = [
    "ChannelManifest",
    "CreatureManifest",
    "ELSEWHERE_KEY",
    "GraphManifest",
    "LEFT_KEY",
    "MANIFEST_KEY",
    "MANIFEST_KIND",
    "MANIFEST_VERSION",
    "ManifestChannel",
    "ManifestCreature",
    "capture_manifest",
    "checkpoint_graph",
    "drop_manifest",
    "load_manifest",
    "manifest_to_dict",
    "parse_manifest",
    "remember_left",
    "save_manifest",
    "with_creature_ids",
]
