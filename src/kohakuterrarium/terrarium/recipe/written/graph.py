"""The recipe of a live graph."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.core.config.attention import members_called, without_time
from kohakuterrarium.core.config.secrets.marks import as_variables
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.naming import saved_first_name
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestChannel,
    ManifestCreature,
    saved_generations,
)
from kohakuterrarium.terrarium.recipe.written.differences import (
    config_differences,
    spawn_differences,
)
from kohakuterrarium.terrarium.recipe.written.own import OwnConfig
from kohakuterrarium.utils.env_interp import literally

_LOG_SIZE = CreatureConfig.output_log_size


def written_recipe(
    manifest: GraphManifest,
    own: Mapping[str, OwnConfig],
    *,
    name: str,
    configs: Mapping[str, AgentConfig] | None = None,
) -> dict[str, Any]:
    """What to write into ``terrarium.yaml`` to start the team of ``manifest`` anew.

    ``own`` holds what each creature is without the recipe, by id
    (:func:`~kohakuterrarium.terrarium.recipe.written.own.own_configs`); an entry
    says only what differs from it, and ``${NAME}`` for a secret. ``configs`` are the
    creatures as they are now, by id; without them, as the manifest has them. Conversations,
    memory, looks, machines and working folders are no part of a recipe.
    """
    called = _member_names(manifest)
    known_as = _known_as(manifest, called)
    direct = _direct_channels(manifest, called, known_as)
    channels = {
        direct.get(channel.name, channel.name): _channel(channel, called)
        for channel in manifest.channels
        if not (channel.name in direct and channel.closed)
    }
    if configs is None:
        configs = {one.creature_id: one.unpack_config() for one in manifest.creatures}
    generations = saved_generations(manifest.creatures)
    creatures = []
    for item in manifest.creatures:
        cid = item.creature_id
        entry = _place_in_team(item, called, generations, own[cid].ref)
        if wiring := _member_channels(manifest, cid, called[cid], direct):
            entry["channels"] = wiring
        entry |= _log(item)
        above = configs.get(item.parent_creature_id or "")
        entry |= _config(configs[cid], own[cid], above, known_as)
        creatures.append(entry)
    recipe: dict[str, Any] = {"name": name}
    if manifest.max_creatures:
        recipe["max_creatures"] = manifest.max_creatures
    recipe["creatures"] = creatures
    if channels:
        recipe["channels"] = channels
    return {"terrarium": as_variables(literally(recipe))}


def _member_names(manifest: GraphManifest) -> dict[str, str]:
    """What the recipe calls each creature: the name it is shown under."""
    called: dict[str, str] = {}
    for item in manifest.creatures:
        shown = item.display_name or item.name
        called[item.creature_id] = item.name if shown in called.values() else shown
    return called


def _direct_channels(
    manifest: GraphManifest, called: Mapping[str, str], known_as: Mapping[str, str]
) -> dict[str, str]:
    """The channel a recipe gives each member by itself, and its name there."""
    names = {channel.name for channel in manifest.channels}
    found = {}
    for channel in manifest.channels:
        member = known_as.get(channel.name, "")
        its_own = member and called.get(channel.creator or "", member) == member
        if (
            channel.direct
            and its_own
            and (member == channel.name or member not in names)
        ):
            found[channel.name] = member
    return found


def _known_as(manifest: GraphManifest, called: Mapping[str, str]) -> dict[str, str]:
    """The member that each id and each present or earlier name means."""
    found: dict[str, str] = {}
    for item in manifest.creatures:
        known = (saved_first_name(item), *item.former_ids, item.name, item.creature_id)
        found |= dict.fromkeys(known, called[item.creature_id])
    return found | {name: name for name in called.values()}


def _channel(channel: ManifestChannel, called: Mapping[str, str]) -> Any:
    said: dict[str, Any] = {}
    if channel.description:
        said["description"] = channel.description
    if channel.creator in called:
        said["creator"] = called[channel.creator]
    if channel.closed:
        said["closed"] = True
    if attention := without_time(members_called(channel.attention, called)):
        said["attention"] = attention
    return channel.description if [*said] == ["description"] else said


def _place_in_team(
    item: ManifestCreature,
    called: Mapping[str, str],
    generations: Mapping[str, int],
    ref: str,
) -> dict[str, Any]:
    """The name of a member, its config, and who created it."""
    entry: dict[str, Any] = {"name": called[item.creature_id]}
    if ref:
        entry["base_config"] = ref
    if item.is_privileged:
        entry["privileged"] = True
    parent = item.parent_creature_id
    if parent in called:
        entry["parent"] = called[parent]
    counted = 0 if item.is_privileged else generations.get(parent or "", 0) + 1
    if (generation := generations[item.creature_id]) != counted:
        entry["generation"] = generation
    return entry


def _member_channels(
    manifest: GraphManifest, cid: str, name: str, direct: Mapping[str, str]
) -> dict[str, list[str]]:
    """The channels of a member beside its own, on which a recipe puts it anyway."""

    def on(edges: tuple[tuple[str, str], ...]) -> list[str]:
        return [direct.get(channel, channel) for one, channel in edges if one == cid]

    wired = {
        "listen": [channel for channel in on(manifest.listen) if channel != name],
        "can_send": on(manifest.send),
    }
    return {key: channels for key, channels in wired.items() if channels}


def _log(item: ManifestCreature) -> dict[str, Any]:
    if item.output_log_size is None:
        return {}
    size = item.output_log_size
    return {"output_log": True} | (
        {} if size == _LOG_SIZE else {"output_log_size": size}
    )


def _config(
    live: AgentConfig,
    own: OwnConfig,
    above: AgentConfig | None,
    known_as: Mapping[str, str],
) -> dict[str, Any]:
    entry = config_differences(live, own, known_as)
    line = above.spawn if above is not None else None
    if spawn := spawn_differences(live.spawn, own.config.spawn, line):
        entry["spawn"] = spawn
    return entry


__all__ = ["written_recipe"]
