"""Running creatures take what they are from their files again."""

import asyncio
import hashlib
import json
from collections.abc import Collection, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.files import CONFIG_NAMES
from kohakuterrarium.core.config.foreign.parts import parts_of
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.settings import SETTINGS
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.identity import CACHE_KEY
from kohakuterrarium.session.store.team.steps import note_step
from kohakuterrarium.studio.node.sessions.changing.reloading import reloading
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_resume
from kohakuterrarium.studio.persistence.resume.resume import resume_session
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
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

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


@node_op("sessions.reread")
async def reread_session(
    service: Any,
    *,
    session_id: str,
    folder: str = "",
    choices: bool = True,
    changed: Collection[str] | None = None,
    renamed: Mapping[str, str] = NOTHING,
) -> dict[str, Any]:
    """Load the session again with what the files of its creatures say now.

    The conversations and the ids stay. ``folder`` as in :func:`as_written`, with
    ``changed`` and ``renamed``. Without ``choices`` what was picked in the session
    (model, tools, plugins) goes for each creature whose config is read anew, so that
    the files alone decide.
    Raises :class:`ConflictError` while a creature works, and what is wrong with the
    files before anything is stopped.
    """
    engine = service.engine
    session_id, store = require_open_store(engine, session_id)
    members = [
        engine.get_creature(cid) for cid in engine.get_graph(session_id).creature_ids
    ]
    if any(is_at_work(creature) for creature in members):
        raise ConflictError("A creature of the session is still at work")
    # From here on an input waits, so none is lost with the session that ends.
    with reloading(engine, session_id):
        # Who stops or deletes it meanwhile finds nothing that comes back.
        async with one_resume(store.path):
            about = {"changed": changed, "renamed": renamed}
            return await _load_again(
                service, session_id, store, folder, choices, **about
            )


async def _load_again(
    service: Any, session_id: str, store: Any, folder: str, choices: bool, **about: Any
) -> dict[str, Any]:
    engine, path = service.engine, Path(store.path)
    manifest = await store.run(load_manifest, store)
    meta = await store.run(store.load_meta)
    now = await asyncio.to_thread(as_written, manifest, meta, folder, **about)
    await stop_session(service, session_id=session_id)
    before = await asyncio.to_thread(
        write_into, path, now, choices=choices, from_files=True
    )
    try:
        session = await resume_session(service, path)
    except BaseException:
        logger.exception("Session not loaded with its new files", path=str(path))
        await asyncio.to_thread(write_into, path, before)
        await resume_session(service, path)
        raise
    renew_prompts(engine, session.session_id, now.reread)
    return session.to_dict()


async def reread_saved(
    path: Path,
    folder: str,
    changed: Collection[str] | None = None,
    renamed: Mapping[str, str] = NOTHING,
) -> frozenset[str]:
    """Like :func:`reread_session` without choices, for the file of a session that is
    not loaded; the records of those whose prompt is to be renewed."""

    def rewrite() -> frozenset[str]:
        store = SessionStore(path, writer_lock=True)
        try:
            saved, meta = load_manifest(store), store.load_meta()
        finally:
            store.close(update_status=False)
        now = as_written(saved, meta, folder, changed=changed, renamed=renamed)
        write_into(path, now, choices=False, from_files=True)
        return now.reread

    return await asyncio.to_thread(rewrite)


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
    store = SessionStore(path, writer_lock=True)
    try:
        manifest = load_manifest(store)
    finally:
        store.close(update_status=False)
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
    store = SessionStore(path, writer_lock=True)
    try:
        before, manifest = load_manifest(store), now.manifest
        had = {item.creature_id: item.config_snapshot for item in before.creatures}
        if from_files:
            fresh = {
                one.name for one in manifest.creatures if one.creature_id not in had
            }
            given = fresh if choices else fresh | now.reread
            manifest = replace(manifest, creatures=_unchosen(store, manifest, given))
            for item in manifest.creatures:
                if item.config_snapshot != had.get(item.creature_id):
                    vouch(store, parts_of(item.config_snapshot))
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
    finally:
        store.close(update_status=False)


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
    "files_state",
    "as_written",
    "is_at_work",
    "renew_prompts",
    "reread_saved",
    "reread_session",
    "take_files",
    "write_into",
]
