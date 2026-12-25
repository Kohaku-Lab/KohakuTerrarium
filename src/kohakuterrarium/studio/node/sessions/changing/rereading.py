"""Running creatures take what they are from their files again."""

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.settings import SETTINGS
from kohakuterrarium.core.config.files import CONFIG_NAMES
from kohakuterrarium.core.config.foreign.parts import parts_of
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.identity import CACHE_KEY
from kohakuterrarium.studio.node.sessions.changing.reloading import reloading
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_resume
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions.module_defaults import session_defaults
from kohakuterrarium.terrarium.creature.host import _with_terrarium_plugin_defaults
from kohakuterrarium.terrarium.creature.kept_inputs import has_input
from kohakuterrarium.session.store.team.steps import note_step
from kohakuterrarium.terrarium.graph.manifest import (
    GraphManifest,
    ManifestCreature,
    load_manifest,
    manifest_to_dict,
    save_manifest,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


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
) -> dict[str, Any]:
    """Load the session again with what the files of its creatures say now.

    The conversation, the ids and the team stay. ``folder`` is where the config of its
    only creature lies now, for one that was moved. Without ``choices`` what was picked
    in the session (model, tools, plugins) goes, so that the files alone decide.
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
            return await _load_again(service, session_id, store, folder, choices)


async def _load_again(
    service: Any, session_id: str, store: Any, folder: str, choices: bool
) -> dict[str, Any]:
    engine, path = service.engine, Path(store.path)
    manifest = await store.run(load_manifest, store)
    now = await asyncio.to_thread(as_written, manifest, folder)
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
    renew_prompts(engine, session.session_id)
    return session.to_dict()


async def reread_saved(path: Path, folder: str) -> None:
    """Like :func:`reread_session` without choices, for the file of a session that is
    not loaded."""

    def rewrite() -> None:
        store = SessionStore(path, writer_lock=True)
        try:
            saved = load_manifest(store)
        finally:
            store.close(update_status=False)
        write_into(path, as_written(saved, folder), choices=False, from_files=True)

    await asyncio.to_thread(rewrite)


def renew_prompts(engine: Any, session_id: str) -> None:
    """Have the creatures of a session go on with the prompt their files give."""
    for cid in engine.get_graph(session_id).creature_ids:
        agent = engine.get_creature(cid).agent
        renew = getattr(agent, "renew_system_prompt", None)
        if renew is not None:
            renew()


def as_written(manifest: GraphManifest | None, folder: str = "") -> GraphManifest:
    """``manifest`` with the config each creature has on disk now (requires blocking).

    A creature that a recipe or another creature described stays as it is: its folder
    is not all it was made of.
    """
    if manifest is None:
        raise InvalidRequestError("The session does not say what it is made of")
    alone = len(manifest.creatures) == 1
    return replace(
        manifest,
        creatures=tuple(
            _reread(item, folder if alone else "") for item in manifest.creatures
        ),
    )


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
    path: Path,
    manifest: GraphManifest,
    *,
    choices: bool = True,
    from_files: bool = False,
) -> GraphManifest:
    """Put ``manifest`` into a session file that is closed; what it had before.

    With ``from_files`` the configs that differ come from the files of the user, whose
    parts may be used. Requires blocking.
    """
    store = SessionStore(path, writer_lock=True)
    try:
        before = load_manifest(store)
        if not choices:
            manifest = replace(manifest, creatures=_unchosen(store, manifest))
        if from_files:
            had = {item.creature_id: item.config_snapshot for item in before.creatures}
            for item in manifest.creatures:
                if item.config_snapshot != had.get(item.creature_id):
                    vouch(store, parts_of(item.config_snapshot))
        now = replace(manifest, revision=before.revision + 1)
        note_step(
            store, before.graph_id, manifest_to_dict(now), manifest_to_dict(before)
        )
        save_manifest(store, now)
        return before
    finally:
        store.close(update_status=False)


def _unchosen(store: Any, manifest: GraphManifest) -> tuple[ManifestCreature, ...]:
    """The creatures without what was picked for them, to be given the defaults anew."""
    for item in manifest.creatures:
        for setting in set(SETTINGS) - {CACHE_KEY}:
            store.state.pop(f"{item.name}:{setting}", None)
    given = {"defaults": session_defaults(True)}
    return tuple(replace(item, unsettled=given) for item in manifest.creatures)


__all__ = [
    "as_written",
    "is_at_work",
    "renew_prompts",
    "reread_saved",
    "reread_session",
    "write_into",
]
