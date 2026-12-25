"""A saved graph as its recipe describes it now: its team is changed, not made anew.

A member that the recipe still has keeps its id, its records and its place to work.
What came into the graph while it ran, such as a creature that a member spawned, stays
with who made it. Requires blocking.
"""

import time
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

from kohakuterrarium.core.config.load import build_agent_config, load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.session.creature_ids import next_free
from kohakuterrarium.terrarium.config import (
    ChannelConfig,
    CreatureConfig,
    TerrariumConfig,
)
from kohakuterrarium.terrarium.creature.host import _with_terrarium_plugin_defaults
from kohakuterrarium.terrarium.creature.naming import saved_first_name
from kohakuterrarium.terrarium.graph.attendance import attendance_now
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestChannel,
    ManifestCreature,
)
from kohakuterrarium.terrarium.graph.topology import direct_channel_description
from kohakuterrarium.terrarium.recipe.lineage import generations_of
from kohakuterrarium.terrarium.recipe.loader import recipe_names
from kohakuterrarium.terrarium.spawn.budget import in_line

ROOT, TO_ROOT = "root", "report_to_root"
# In the metadata of a session: what its recipe says of the members and the channels.
MEMBERS, CHANNELS = "terrarium_creatures", "terrarium_channels"
NOTHING: Mapping[str, str] = MappingProxyType({})


@dataclass(frozen=True)
class Described:
    """A graph as its files describe it."""

    manifest: GraphManifest
    # What changes in the metadata of the session; None takes a key away.
    meta: dict[str, Any] = field(default_factory=dict)
    # The records of the creatures whose config was read anew.
    reread: frozenset[str] = frozenset()


def said_by_recipe(config: TerrariumConfig, path: str) -> dict[str, Any]:
    """What a session keeps in its metadata of the recipe it was started from."""
    return {
        "config_type": "terrarium",
        "config_path": path,
        "terrarium_name": config.name,
        CHANNELS: [
            {"name": one.name, "type": one.channel_type, "description": one.description}
            for one in config.channels
        ],
        MEMBERS: [
            {"name": one.name, "listen": one.listen_channels, "send": one.send_channels}
            for one in config.creatures
        ],
    }


def team_again(
    manifest: GraphManifest,
    meta: Mapping[str, Any],
    config: TerrariumConfig,
    path: str,
    *,
    changed: Collection[str] | None = None,
    renamed: Mapping[str, str] = NOTHING,
) -> Described:
    """``manifest`` with the members, channels and wiring that ``config`` has.

    ``meta`` is that of the session. Only the members in ``changed`` get their config
    anew, all of them without it; new ones always do. ``renamed`` has the name a member
    had for the one it has now. A session of one creature becomes that of the team, in
    which the creature is a member.
    """
    recipe_names(config)
    entries = entries_of(config)
    known = _of_recipe(manifest, meta)
    found = _matched(entries, known, renamed)
    ids = {one.creature_id for one in manifest.creatures}
    records = {one.name for one in manifest.creatures}
    generations = generations_of(entries)
    limits: dict[str, SpawnConfig] = {}
    members: dict[str, ManifestCreature] = {}
    reread, limited = set(), set()
    for entry in sorted(entries, key=_depth(entries)):
        item = found.get(entry.name)
        # The limits of a creator hold for those below it.
        new = item is None or changed is None or entry.name in changed
        new = new or entry.parent in limited
        if item is None:
            item = _new_member(entry.name, manifest.creatures[0].pwd, ids, records)
            ids.add(item.creature_id)
            records.add(item.name)
        if new:
            before = item.config_snapshot.get("spawn")
            item = _configured(item, entry, limits.get(entry.parent))
            reread.add(item.name)
            if before != item.config_snapshot.get("spawn"):
                limited.add(entry.name)
        limits[entry.name] = SpawnConfig(**(item.config_snapshot.get("spawn") or {}))
        parent = members.get(entry.parent)
        in_place = 0 if entry.is_privileged else generations[entry.name]
        members[entry.name] = replace(
            item,
            is_privileged=entry.is_privileged,
            parent_creature_id=parent.creature_id if parent else None,
            generation=in_place or None,
            output_log_size=entry.output_log_size if entry.output_log else None,
        )
    ordered = {entry.name: members[entry.name] for entry in entries}
    channels, listen, send = _wiring(config, ordered)
    joined = _joined(manifest, meta, known, ordered, channels, listen, send)
    said = said_by_recipe(config, path)
    said["agents"] = [*dict.fromkeys([*(meta.get("agents") or ()), *records])]
    joined = replace(joined, max_creatures=config.max_creatures)
    return Described(joined, said, frozenset(reread))


def one_again(
    manifest: GraphManifest,
    meta: Mapping[str, Any],
    folder: Path,
    renamed: Mapping[str, str] = NOTHING,
) -> Described:
    """``manifest`` of a team as the session of its one member with the config in
    ``folder``; the others go."""
    config = load_agent_config(folder)
    entry = CreatureConfig(config.name, {}, folder, is_privileged=True)
    known = _of_recipe(manifest, meta)
    item = _matched([entry], known, renamed).get(entry.name)
    if item is None:
        item = min(known, key=lambda one: not one.is_privileged)
    item = _with_config(item, config, str(folder), config.name)
    alone = replace(
        item,
        is_privileged=True,
        parent_creature_id=None,
        generation=None,
        output_log_size=None,
    )
    said: dict[str, Any] = {"config_type": "agent", "config_path": str(folder)}
    said |= dict.fromkeys(("terrarium_name", CHANNELS, MEMBERS))
    joined = _joined(manifest, meta, known, {entry.name: alone}, {}, [], [])
    return Described(replace(joined, max_creatures=0), said, frozenset({item.name}))


def first_again(manifest: GraphManifest, folder: Path) -> Described:
    """``manifest`` whose first creature has the config in ``folder``; the others stay."""
    first, *others = manifest.creatures
    config = load_agent_config(folder)
    first = _with_config(first, config, str(folder), config.name)
    changed = replace(manifest, creatures=(first, *others))
    return Described(changed, reread=frozenset({first.name}))


# ── who is who ───────────────────────────────────────────────────


def entries_of(config: TerrariumConfig) -> list[CreatureConfig]:
    """The members of a recipe, its root last."""
    entries = list(config.creatures)
    if (root := config.root) is not None:
        entries.append(
            CreatureConfig(
                name=ROOT,
                config_data={**root.config_data, "name": ROOT},
                base_dir=root.base_dir,
                output_log=root.output_log,
                output_log_size=root.output_log_size,
                is_privileged=True,
                place=root.place,
            )
        )
    return entries


def _of_recipe(
    manifest: GraphManifest, meta: Mapping[str, Any]
) -> list[ManifestCreature]:
    """The creatures of the graph that its recipe made; without one, those nobody spawned."""
    said = {str(one.get("name")) for one in meta.get(MEMBERS) or ()}
    made = [
        one
        for one in manifest.creatures
        if not said.isdisjoint(_names(one)) or (one.is_privileged and one.name == ROOT)
    ]
    if said and made:
        return made
    return [one for one in manifest.creatures if one.parent_creature_id is None]


def _shown(item: ManifestCreature) -> str:
    return item.display_name or item.name


def _names(item: ManifestCreature) -> tuple[str, ...]:
    return _shown(item), saved_first_name(item), item.name


def _matched(
    entries: Iterable[CreatureConfig],
    known: Iterable[ManifestCreature],
    renamed: Mapping[str, str],
) -> dict[str, ManifestCreature]:
    """The creature that each entry of a recipe is, by the name of the entry."""
    entries, left = list(entries), list(known)
    found: dict[str, ManifestCreature] = {}
    for at in range(3):
        for entry in entries:
            before = renamed.get(entry.name, entry.name)
            fits = (one for one in left if _names(one)[at] == before)
            if entry.name in found or (item := next(fits, None)) is None:
                continue
            left.remove(item)
            shown = entry.name if entry.name != item.name else None
            found[entry.name] = replace(item, display_name=shown)
    return found


def _depth(entries: list[CreatureConfig]) -> Callable[[CreatureConfig], int]:
    """How many creators each entry has above it."""
    parents = {one.name: one.parent for one in entries}

    def depth(entry: CreatureConfig) -> int:
        count, above = 0, entry.parent
        while above in parents:
            count, above = count + 1, parents[above]
        return count

    return depth


# ── what a member is ─────────────────────────────────────────────


def _new_member(
    name: str, pwd: str, ids: Collection[str], records: Collection[str]
) -> ManifestCreature:
    record = next_free(name, records)
    return ManifestCreature(
        creature_id=next_free(name, ids),
        name=record,
        config_snapshot={},
        source_ref=None,
        pwd=pwd,
        is_privileged=False,
        parent_creature_id=None,
        display_name=name if name != record else None,
        created_name=name if name != record else None,
    )


def _configured(
    item: ManifestCreature, entry: CreatureConfig, above: SpawnConfig | None
) -> ManifestCreature:
    """``item`` with the config that ``entry`` gives, below a creator with the limits
    ``above``."""
    config = build_agent_config(entry.config_data, entry.base_dir, place=entry.place)
    if above is not None:
        config.spawn = in_line(config.spawn, above)
    ref = str(entry.config_data.get("base_config") or "") or None
    return _with_config(item, config, ref, entry.name)


def _with_config(
    item: ManifestCreature, config: AgentConfig, ref: str | None, name: str
) -> ManifestCreature:
    snapshot = pack_agent_config(_with_terrarium_plugin_defaults(config))
    return replace(
        item,
        config_snapshot={**snapshot, "name": name},
        config_name=name,
        config_ref=ref,
        source_ref=ref,
    )


# ── how they are connected ───────────────────────────────────────


def _wiring(
    config: TerrariumConfig, members: Mapping[str, ManifestCreature]
) -> tuple[dict[str, ManifestChannel], list[tuple[str, str]], list[tuple[str, str]]]:
    """The channels that a recipe makes, and who listens and who sends on which."""

    def made(one: ChannelConfig) -> ManifestChannel:
        maker = members.get(one.creator)
        creator = maker.creature_id if maker else None
        return ManifestChannel(
            one.name, one.description, creator=creator, closed=one.closed
        )

    channels = {one.name: made(one) for one in config.channels}
    for one in config.creatures:
        about = direct_channel_description(one.name)
        own = members[one.name].creature_id
        direct = ManifestChannel(one.name, about, True, own, True)
        channels.setdefault(one.name, direct)
    listen, send = [], []
    for one in config.creatures:
        cid = members[one.name].creature_id
        listen += [(cid, name) for name in (one.name, *one.listen_channels)]
        send += [(cid, name) for name in one.send_channels]
    if config.root is not None:
        about = "Reports to the privileged creature"
        channels.setdefault(TO_ROOT, ManifestChannel(TO_ROOT, about))
        others = (one for name, one in members.items() if name != ROOT)
        send += [(one.creature_id, TO_ROOT) for one in others]
        listen += [(members[ROOT].creature_id, name) for name in channels]
    return channels, listen, send


def _joined(
    manifest: GraphManifest,
    meta: Mapping[str, Any],
    known: Collection[ManifestCreature],
    members: Mapping[str, ManifestCreature],
    channels: Mapping[str, ManifestChannel],
    listen: Iterable[tuple[str, str]],
    send: Iterable[tuple[str, str]],
) -> GraphManifest:
    """The graph of ``members`` with what came into it while it ran.

    What belonged to a member that is gone goes to its creator, and goes too when there
    is none.
    """
    of_recipe = {one.creature_id for one in known}
    here = {one.creature_id for one in members.values()}
    makers = {one.creature_id: one.parent_creature_id for one in manifest.creatures}
    others = {
        one.creature_id: one
        for one in manifest.creatures
        if one.creature_id not in of_recipe
    }

    def heir(creature_id: str | None) -> str | None:
        """The first of a creature and its creators that stays."""
        while creature_id is not None:
            if creature_id in here:
                return creature_id
            above = makers.get(creature_id)
            if creature_id in others and (above is None or heir(above)):
                return creature_id
            creature_id = above
        return None

    stay = [
        replace(one, parent_creature_id=heir(one.parent_creature_id))
        for one in others.values()
        if heir(one.creature_id) == one.creature_id
    ]
    creatures = (*members.values(), *stay)
    from_recipe = {str(one.get("name")) for one in meta.get(CHANNELS) or ()}
    from_recipe |= {name for one in known for name in _names(one)} | {TO_ROOT}
    before = {one.name: one for one in manifest.channels}
    kept = {
        name: replace(one, creator=heir(one.creator))
        for name, one in before.items()
        if name not in channels
        and name not in from_recipe
        and (one.creator is None or heir(one.creator))
        and (not one.direct or heir(one.creator) == one.creator)
    }
    present = {one.creature_id: _shown(one) for one in creatures}
    now = {**channels, **kept}

    def edges(
        new: Iterable[tuple[str, str]], old: Iterable[tuple[str, str]]
    ) -> tuple[tuple[str, str], ...]:
        ran = [
            (cid, name)
            for cid, name in old
            if cid in present and (name in kept or (cid in others and name in now))
        ]
        return tuple(sorted({one for one in (*new, *ran) if one[1] in now}))

    heard, sent = edges(listen, manifest.listen), edges(send, manifest.send)
    said = time.time()
    told = []
    for name, one in now.items():
        if (was := before.get(name)) is not None:
            there = {cid: present[cid] for cid, at in (*heard, *sent) if at == name}
            was = replace(one, attendance=was.attendance)
            one = replace(one, attendance=attendance_now(was, there, said))
        told.append(one)
    return replace(
        manifest, creatures=creatures, channels=tuple(told), listen=heard, send=sent
    )


__all__ = [
    "MEMBERS",
    "NOTHING",
    "Described",
    "entries_of",
    "one_again",
    "said_by_recipe",
    "team_again",
]
