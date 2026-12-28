"""What the creatures of a session are made of, taken from their files again."""

import hashlib
import json
from collections.abc import Collection, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.creature_servers import added_here
from kohakuterrarium.core.config.files import CONFIG_NAMES
from kohakuterrarium.core.config.foreign.parts import parts_of
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.settings import SETTINGS, STARTED_WITH_STATE_KEY
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.store.identity import CACHE_KEY
from kohakuterrarium.session.store.lifecycle.brief import opened_briefly
from kohakuterrarium.session.store.team.steps import note_step
from kohakuterrarium.studio.sessions.module_defaults import session_defaults
from kohakuterrarium.terrarium.config import is_recipe, load_terrarium_config
from kohakuterrarium.terrarium.creature.host import _with_terrarium_plugin_defaults
from kohakuterrarium.terrarium.creature.kept_inputs import has_input
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    load_manifest,
    manifest_to_dict,
    remember_left,
    save_manifest,
)
from kohakuterrarium.terrarium.recipe.again import (
    MEMBERS,
    NOTHING,
    Described,
    one_again,
    team_again,
)

# What a config says of the model that somebody picked.
MODEL_KEYS = (
    "llm_profile",
    "llm_is_picked",
    "model",
    "provider",
    "variation_selections",
)


def is_at_work(creature: Any) -> bool:
    """Whether a creature is in a turn or about to be, or something it started runs."""
    return (
        has_input(creature)
        or creature._turn_work_pending()
        or creature._background_work_pending()
    )


def renew_prompts(engine: Any, session_id: str, records: Collection[str]) -> None:
    """Have the creatures of a session with these ``records`` go on with the prompt
    their files give."""
    for cid in engine.get_graph(session_id).creature_ids:
        creature = engine.get_creature(cid)
        renew = getattr(creature.agent, "renew_system_prompt", None)
        if renew is not None and record_key(creature) in records:
            renew()


def as_written(
    manifest: GraphManifest | None,
    meta: Mapping[str, Any],
    folder: str = "",
    *,
    changed: Collection[str] | None = None,
    renamed: Mapping[str, str] = NOTHING,
) -> Described:
    """``manifest`` as the files on disk describe it now (requires blocking).

    ``folder`` is where the recipe of its team lies now, or the config of its only
    creature; the session of a team becomes that of the one creature then. For a team
    see :func:`team_again`. Without ``folder``, a creature that a recipe or another
    creature described stays as it is: its folder is not all it was made of.
    """
    if manifest is None:
        raise InvalidRequestError("The session does not say what it is made of")
    if folder and is_recipe(folder):
        recipe = load_terrarium_config(folder)
        return team_again(
            manifest, meta, recipe, folder, changed=changed, renamed=renamed
        )
    if folder and meta.get(MEMBERS):
        return one_again(manifest, meta, Path(folder), renamed)
    alone = len(manifest.creatures) == 1
    creatures = tuple(
        _reread(item, folder if alone else "") for item in manifest.creatures
    )
    records = frozenset(one.name for one in creatures)
    return Described(replace(manifest, creatures=creatures), reread=records)


def files_state(ref: str) -> str:
    """A digest of what the files of the creature ``ref`` make of it (requires blocking)."""
    packed = pack_agent_config(load_agent_config(ref))
    text = json.dumps(packed, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def take_files(path: Path, creature_id: str, ref: str) -> Described | None:
    """Put a creature as the files at ``ref`` describe it now into a closed session file.

    What was chosen in the session stays: its name, model, tools and plugins. Returns
    what :func:`write_into` takes to undo it, None where the file does not say what it
    is made of. Requires blocking; raises what is wrong with the files.
    """
    with opened_briefly(path) as store:
        manifest = load_manifest(store)
    known = manifest.creatures if manifest is not None else ()
    if not any(one.creature_id == creature_id for one in known):
        return None
    creatures = tuple(
        (
            _with_its_choices(one, _reread(one, ref))
            if one.creature_id == creature_id
            else one
        )
        for one in known
    )
    now = Described(replace(manifest, creatures=creatures))
    return write_into(path, now, from_files=True)


def _with_its_choices(
    before: ManifestCreature, fresh: ManifestCreature
) -> ManifestCreature:
    """``fresh`` under the name and with the model that ``before`` was given."""
    had, config = before.config_snapshot, dict(fresh.config_snapshot)
    if had.get("llm_is_picked"):
        config |= {key: had[key] for key in MODEL_KEYS if key in had}
    return replace(fresh, display_name=before.display_name, config_snapshot=config)


def _reread(item: ManifestCreature, moved_to: str) -> ManifestCreature:
    ref = moved_to or item.config_ref
    if not ref or not (moved_to or _is_all_of(item)):
        return item
    config = _with_terrarium_plugin_defaults(load_agent_config(ref))
    renamed = config.name if config.name != item.config_name else item.display_name
    return replace(
        item,
        display_name=renamed if renamed != item.name else None,
        config_snapshot=pack_agent_config(config),
        config_name=config.name,
        config_ref=ref,
        source_ref=ref,
    )


def _is_all_of(item: ManifestCreature) -> bool:
    """Whether the folder ``item`` names is the one its config was read from."""
    read_from = item.config_snapshot.get("agent_path")
    try:
        folder = resolve_any_path(str(item.config_ref))
    except (FileNotFoundError, ValueError):
        return False
    if folder.name in CONFIG_NAMES:
        folder = folder.parent
    return bool(read_from) and Path(read_from).resolve() == folder.resolve()


def write_into(
    path: Path, now: Described, *, choices: bool = True, from_files: bool = False
) -> Described:
    """Put a graph into a session file that is closed; what the file had before.

    With ``from_files`` the configs that differ come from the files of the user, whose
    parts may be used, and without ``choices`` nothing that was picked for those that
    were read anew stays. Requires blocking.
    """
    with opened_briefly(path) as store:
        before, manifest = load_manifest(store), now.manifest
        had = {item.creature_id: item.config_snapshot for item in before.creatures}
        if from_files:
            fresh = {
                one.name for one in manifest.creatures if one.creature_id not in had
            }
            given = fresh if choices else fresh | now.reread
            manifest = replace(manifest, creatures=_unchosen(store, manifest, given))
            for item in manifest.creatures:
                before_it = had.get(item.creature_id)
                if item.config_snapshot != before_it:
                    vouch(store, parts_of(item.config_snapshot))
                    _forget_named(store, item, before_it or {})
            if choices:
                manifest = _with_added_servers(manifest, had)
        manifest = replace(manifest, revision=before.revision + 1)
        note_step(
            store, before.graph_id, manifest_to_dict(manifest), manifest_to_dict(before)
        )
        remember_left(store, before, manifest)
        save_manifest(store, manifest)
        said = {key: store.meta.get(key) for key in now.meta}
        for key, value in now.meta.items():
            if value is None:
                store.meta.pop(key, None)
            else:
                store.meta[key] = value
        return Described(before, said)


def _forget_named(store: Any, item: ManifestCreature, had: Mapping[str, Any]) -> None:
    """Drop from ``store`` the model that only the former config of ``item`` named."""
    key, named = f"{item.name}:{STARTED_WITH_STATE_KEY}", had.get("llm_profile")
    if named != item.config_snapshot.get("llm_profile"):
        if named and store.state.get(key) == named:
            store.state.pop(key, None)


def _with_added_servers(
    manifest: GraphManifest, had: Mapping[str, Mapping[str, Any]]
) -> GraphManifest:
    """``manifest`` with the MCP servers that its creatures were given in the session."""

    def given(item: ManifestCreature) -> ManifestCreature:
        config, before = item.config_snapshot, had.get(item.creature_id) or {}
        added = added_here(before.get("mcp_servers") or ())
        if not added or added_here(config.get("mcp_servers") or ()):
            return item
        servers = [*(config.get("mcp_servers") or ()), *added]
        return replace(item, config_snapshot={**config, "mcp_servers": servers})

    return replace(manifest, creatures=tuple(map(given, manifest.creatures)))


def _unchosen(
    store: Any, manifest: GraphManifest, records: Collection[str]
) -> tuple[ManifestCreature, ...]:
    """The creatures; those with these ``records`` without what was picked for them, to
    be given the defaults anew."""
    for name in records:
        for setting in set(SETTINGS) - {CACHE_KEY}:
            store.state.pop(f"{name}:{setting}", None)
    given = {"defaults": session_defaults(True)} if records else None
    return tuple(
        replace(item, unsettled=given) if item.name in records else item
        for item in manifest.creatures
    )


__all__ = [
    "as_written",
    "files_state",
    "is_at_work",
    "renew_prompts",
    "take_files",
    "write_into",
]
