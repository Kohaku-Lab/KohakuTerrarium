"""Atomic restoration of manifest-backed Terrarium graph sessions."""

import asyncio
import os
from collections.abc import Collection
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
import kohakuterrarium.terrarium.graph.manifest as _manifest
import kohakuterrarium.terrarium.graph.topology as _topology
import kohakuterrarium.terrarium.resume.workspace as _workspace
from kohakuterrarium.core.config.foreign.parts import recipe_part
from kohakuterrarium.core.config.saved import saved_agent_config
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.files import same_session
from kohakuterrarium.session.own.parts import EVERYTHING, OWN_PARTS, Known
from kohakuterrarium.session.own.resuming import (
    Asked,
    folder_here,
    known_of,
    sifted_snapshot,
    unread_sources,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.resume.resume import (
    _open_store_with_migration,
    model_to_build,
)
from kohakuterrarium.session.resume.async_flow import inject_saved_state_async
from kohakuterrarium.session.resume.images import (
    MissingImagesPolicy,
    apply_resume_image_policy,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.terrarium.budding.again import GoneCopies
from kohakuterrarium.terrarium.budding.descent import read_descent, tell_copy_gone
from kohakuterrarium.terrarium.creature.host import (
    Creature,
    apply_creature_name,
)
from kohakuterrarium.terrarium.creature.naming import (
    record_key,
    saved_first_name,
    show_name,
)
from kohakuterrarium.terrarium.creature.pearls import delete_hidden_pearls
from kohakuterrarium.terrarium.resume.not_restored import tell_not_restored
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import reporter

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)
_MISSING = object()
_ROLLBACK_META_KEYS = (
    "pwd",
    "workspace_resume_state",
    "runtime_topology",
    "conversation_open",
    "status",
    "last_active",
)


def schedule_drive_reconcile(engine: "Terrarium", creature: Creature) -> None:
    """Arm Drive reconciliation after a resumed creature starts."""
    runtime = getattr(engine, "_drive_runtime", None)
    if runtime is not None:
        runtime.schedule_reconcile(creature)


async def resume_manifest_into_engine(
    engine: "Terrarium",
    path: "Path",
    workspace_plan: _workspace.WorkspaceResumePlan,
    *,
    replacements: dict[str, str] | None = None,
    allow_valid_targets: bool = False,
    closed_members: Collection[str] = (),
    llm: Any = None,
    io: str = "none",
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    graph_id: str | None = None,
    asked: Asked = Asked(),
) -> str | None:
    """Reserve identities, revalidate the writer view, then restore a manifest.

    Saved creature and graph ids are kept unless a live one has them.
    ``graph_id`` replaces the saved graph id unless another live graph has it.

    ``None`` means the manifest was tombstoned after the read-only preflight;
    the caller may continue through the legacy resume path.
    """
    members = workspace_plan.manifest.creatures
    async with engine._recipe_identities.reserve_saved(
        engine,
        {item.creature_id: item.name for item in members},
        {item.creature_id: item.former_ids for item in members},
    ) as ids:
        store = await open_owned_store(
            _open_store_with_migration, path, writer_lock=True
        )
        try:
            return await _resume_from_open_store(
                engine,
                path,
                store,
                workspace_plan,
                ids,
                replacements=replacements,
                allow_valid_targets=allow_valid_targets,
                closed_members=closed_members,
                llm=llm,
                io=io,
                missing_images=missing_images,
                image_repair_confirmation=image_repair_confirmation,
                graph_id=graph_id,
                asked=asked,
            )
        except BaseException:
            store.close(update_status=False)
            raise


async def _resume_from_open_store(
    engine: "Terrarium",
    path: Path,
    store: SessionStore,
    workspace_plan: _workspace.WorkspaceResumePlan,
    ids: dict[str, str],
    *,
    replacements: dict[str, str] | None,
    allow_valid_targets: bool,
    closed_members: Collection[str],
    llm: Any,
    io: str,
    missing_images: MissingImagesPolicy,
    image_repair_confirmation: str | None,
    graph_id: str | None,
    asked: Asked,
) -> str | None:
    """:func:`resume_manifest_into_engine` once the file is open; who opened it closes it
    when this fails."""
    locked_manifest = _manifest.load_manifest(store)
    if locked_manifest is None:
        store.close(update_status=False)
        return None
    if locked_manifest.revision != workspace_plan.manifest.revision:
        raise _workspace.WorkspaceResumeError(
            _workspace.WorkspaceResumeFailure.STALE_MANIFEST,
            "Session workspace metadata changed during resume preflight",
        )
    meta = await store.run(_said_of_parts, store)
    known = await asyncio.to_thread(known_of, path, meta, asked)
    locked_plan = _workspace.plan_workspace_resume(
        locked_manifest,
        replacements,
        allow_valid_targets=allow_valid_targets,
        closed_members=closed_members,
        unread=await asyncio.to_thread(_workspace.folders_not_asked, path, meta),
    )
    manifest = _manifest.with_creature_ids(locked_plan.manifest, ids)
    if graph_id and graph_id not in engine._topology.graphs:
        manifest = replace(manifest, graph_id=graph_id)
    elif await asyncio.to_thread(_is_of_another, engine, manifest.graph_id, path):
        manifest = replace(manifest, graph_id=_topology.new_graph_id())
    return await _resume_reserved_manifest(
        engine,
        path,
        manifest,
        llm=llm,
        store=store,
        io=io,
        missing_images=missing_images,
        image_repair_confirmation=image_repair_confirmation,
        known=known,
        chosen=_with_chosen_folder(locked_manifest, locked_plan, replacements, ids),
    )


def _is_of_another(engine: "Terrarium", graph_id: str, path: Path) -> bool:
    """Whether another session than that at ``path`` is named ``graph_id``: the one that
    ``path`` is a copy of. By that name the page would find the copy (blocking).

    One session may have a file in two folders, here and as the copy of a machine.
    """
    own, folder = Path(path).parent, engine._session_dir or engine._split_dir
    if _is_file_of_another(own / f"{graph_id}.kohakutr", path):
        return True
    named = Path(folder or own) / f"{graph_id}.kohakutr"
    if named.parent.resolve() == own.resolve() or not _is_file_of_another(named, path):
        return False
    try:
        one, other = (
            read_session_meta(file, keys=("conversation_id",)).get("conversation_id")
            for file in (path, current_file(named))
        )
    except Exception:  # noqa: BLE001 - a damaged file keeps its name
        return True
    return not one or one != other


def _is_file_of_another(named: Path, path: Path) -> bool:
    file = current_file(named)
    return file.exists() and not same_session(file, path)


def _only(item: _manifest.ManifestCreature) -> dict[str, Any]:
    """What a manifest says of where ``item`` was read from."""
    said = {"source_ref": item.source_ref, "injected_runtime": item.injected_runtime}
    return {"creatures": [said]}


def _said_of_parts(store: SessionStore) -> dict[str, Any]:
    """What a session file says of its parts, with every path as it was saved."""
    return {key: store.meta.get(key) for key in (_manifest.MANIFEST_KEY, OWN_PARTS)}


def _with_chosen_folder(
    saved: _manifest.GraphManifest,
    plan: _workspace.WorkspaceResumePlan,
    replacements: dict[str, str] | None,
    ids: dict[str, str],
) -> frozenset[str]:
    """The creatures whose folder the user chose, by the ids they get."""
    return frozenset(
        ids[item.creature_id]
        for item in saved.creatures
        if item.creature_id in (replacements or {})
        or plan.working_dirs[item.creature_id] != item.pwd
    )


async def _resume_reserved_manifest(
    engine: "Terrarium",
    path: "Path",
    manifest: _manifest.GraphManifest,
    *,
    llm: Any,
    store: SessionStore,
    io: str = "none",
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    known: Known = EVERYTHING,
    chosen: Collection[str] = (),
) -> str:
    """Restore a graph while the ids of its creatures are reserved.

    They get only the parts that are ``known``; the folder of a ``chosen`` one is.
    """
    read = await store.run(
        apply_resume_image_policy,
        store,
        missing_images,
        confirmation=image_repair_confirmation,
        progress=reporter(),
    )

    tell_not_restored(manifest.creatures, llm)
    created: list[Creature] = []
    saved = {item.creature_id: item for item in manifest.creatures}
    workspace_persisted = False
    original_manifest = _manifest.parse_manifest(store.meta[_manifest.MANIFEST_KEY])
    original_meta = {}
    for key in _ROLLBACK_META_KEYS:
        value = store.meta.get(key, _MISSING)
        original_meta[key] = _MISSING if value is _MISSING else deepcopy(value)
    if manifest.graph_id in engine._topology.graphs:
        manifest = replace(manifest, graph_id=_topology.new_graph_id())
    engine._create_restore_graph(manifest.graph_id)
    engine._restoring_stores[manifest.graph_id] = store
    generations = _manifest.saved_generations(manifest.creatures)
    gone, anew, folders = GoneCopies(path, known), {}, {}
    try:
        for item in manifest.creatures:
            config, missing, left = await asyncio.to_thread(
                sifted_snapshot, item.config_snapshot, known, item.config_ref
            )
            is_chosen = item.creature_id in chosen
            folder = await asyncio.to_thread(
                folder_here, path, item.pwd, known, chosen=is_chosen
            )
            if not is_chosen:
                made = await asyncio.to_thread(gone.make_again, item.pwd)
                if made is not None:
                    folder, anew[item.creature_id] = made
            folders[item.creature_id] = folder
            built = saved_agent_config(config)
            model = llm
            if model is None:
                model = await store.run(model_to_build, store, item.name, built)
            creature = await engine.add_creature(
                built,
                llm=model,
                pwd=folder,
                io=io,
                strict=False,
                session=False,
                start=False,
                graph=manifest.graph_id,
                creature_id=item.creature_id,
                name=item.name,
                is_privileged=item.is_privileged,
                parent_creature_id=item.parent_creature_id or item.parent_elsewhere,
                _identity_reserved=True,
                _generation=generations[item.creature_id],
            )
            if missing:
                creature.agent.missing_keys.marks = missing
            creature.agent.left_out.take(known, left)
            for source in unread_sources({_manifest.MANIFEST_KEY: _only(item)}):
                creature.injected_runtime = item.injected_runtime
                creature.agent.left_out.miss(recipe_part(source))
            if folder != item.pwd and item.creature_id not in anew:
                creature.agent.left_out.stay_out_of(item.pwd, creature.build_pwd)
            creature.agent._llm_spec = None
            creature.config_name = item.config_name
            creature.config_ref = item.config_ref
            creature.source_ref = item.source_ref
            creature.former_ids = item.former_ids
            creature.unsettled = item.unsettled
            creature.look = item.look or creature.look
            creature.follows_team = item.follows_team
            creature.left_channels = dict(item.left_channels)
            if item.output_log_size is not None:
                creature.keep_output_log(item.output_log_size)
            created.append(creature)

        graph = engine._topology.graphs[manifest.graph_id]
        environment = engine._environments[manifest.graph_id]
        graph.max_creatures = manifest.max_creatures
        for channel in manifest.channels:
            info = _topology.add_channel(
                engine._topology,
                manifest.graph_id,
                channel.name,
                description=channel.description,
                direct=channel.direct,
                creator=channel.creator or channel.creator_elsewhere,
                closed=channel.closed,
                attendance=channel.attendance,
                attention=channel.attention,
            )
            _channels.register_channel_in_environment(
                environment.shared_channels,
                info,
                engine=engine,
                graph_id=manifest.graph_id,
            )
        for creature_id, channel_name in manifest.listen:
            _topology.set_listen(
                engine._topology, creature_id, channel_name, listening=True
            )
        for creature_id, channel_name in manifest.send:
            _topology.set_send(
                engine._topology, creature_id, channel_name, sending=True
            )
        for item in manifest.creatures:
            if item.member_group is not None:
                _topology.set_member_group(
                    engine._topology, item.creature_id, item.member_group
                )

        for creature in created:
            creature.listen_channels = sorted(
                graph.listen_edges.get(creature.creature_id, set())
            )
            creature.send_channels = sorted(
                graph.send_edges.get(creature.creature_id, set())
            )
            _channels.bind_creature_to_environment(creature, environment)
            for channel_name in creature.listen_channels:
                _channels.inject_channel_trigger(
                    creature.agent,
                    subscriber_id=saved[creature.creature_id].name,
                    channel_name=channel_name,
                    registry=environment.shared_channels,
                    ignore_sender_id=creature.creature_id,
                )

        for creature in created:
            item = saved[creature.creature_id]
            creature.created_name = saved_first_name(item)
            apply_creature_name(creature, item.name)
            await inject_saved_state_async(
                creature.agent,
                store,
                item.name,
                read.pop(item.name, None),
                keep_model=llm is not None,
            )
            creature.agent.left_out.tell_model(creature.agent)
            creature.descent = await store.run(read_descent, store, item.name)
            if item.display_name is not None:
                show_name(creature, item.display_name)
            hold_turns = getattr(creature.agent, "hold_turns", None)
            if hold_turns is not None:
                hold_turns(store)
            await creature.start()

        # Keep the authoritative store detached until every synchronous start
        # succeeds so a failed resume cannot append startup state or events.
        with _checkpoint.suppress(engine, manifest.graph_id):
            await engine.attach_session(manifest.graph_id, store)
            # Their turns are still held.
            for creature in created:
                cid = creature.creature_id
                await tell_copy_gone(creature, store, anew.get(cid), folders[cid])
                await engine.settle(creature)
                record = run_state.read_run(store, record_key(creature)) or {}
                creature.recall_first_task(record)
                if record.get("paused"):
                    creature.pause()
        engine._restoring_stores.end(manifest.graph_id)
        engine._owned_sessions.add(manifest.graph_id)
        for creature in created:
            schedule_drive_reconcile(engine, creature)
        workspace_persisted = True
        works_in = tuple(
            (
                replace(item, pwd=folders[item.creature_id])
                if item.creature_id in anew
                else item
            )
            for item in manifest.creatures
        )
        store.meta["pwd"] = _folder_of_session(
            replace(manifest, creatures=works_in),
            created,
            str(store.meta.get("pwd") or ""),
        )
        await _checkpoint.save_beside(engine, manifest.graph_id)
        if not await _checkpoint.checkpoint(engine, manifest.graph_id):
            raise SessionNotResumableError(
                "Workspace resume checkpoint did not persist a valid graph manifest"
            )
        setter = getattr(store, "set_conversation_open", None)
        if callable(setter):
            setter(True)
        store.update_status("running")
        store.checkpoint()
        await delete_hidden_pearls(created, store)
        for creature in created:
            release_turns = getattr(creature.agent, "release_turns", None)
            if release_turns is not None:
                release_turns()
        return manifest.graph_id
    except BaseException as exc:
        if workspace_persisted:
            try:
                _restore_meta(store, original_meta)
                _manifest.save_manifest(store, original_manifest)
                store.checkpoint()
            except Exception as rollback_exc:
                try:
                    store.meta["workspace_resume_state"] = {
                        "status": "partial_dirty",
                        "error": str(exc),
                        "rollback_error": str(rollback_exc),
                    }
                    store.checkpoint()
                except Exception:
                    logger.exception(
                        "Unable to persist workspace resume dirty marker",
                        extra={"session_path": str(path)},
                    )
                logger.exception(
                    "Workspace resume checkpoint failed and rollback was incomplete",
                    extra={"session_path": str(path)},
                )
        environment = engine._environments.get(manifest.graph_id)
        for creature in reversed(created):
            try:
                if creature.is_running:
                    await creature.stop()
                registry = getattr(environment, "shared_channels", None)
                for channel_name in creature.listen_channels:
                    channel = (
                        registry.get(channel_name) if registry is not None else None
                    )
                    if channel is not None:
                        channel.unsubscribe(record_key(creature))
            except BaseException:
                pass
            engine._creatures.pop(creature.creature_id, None)
            getattr(engine, "_runtime_contexts", {}).pop(creature.creature_id, None)
            engine._topology.creature_to_graph.pop(creature.creature_id, None)
        if engine._session_stores.get(manifest.graph_id) is store:
            engine._session_stores.pop(manifest.graph_id, None)
        engine._owned_sessions.discard(manifest.graph_id)
        runtime = getattr(engine, "_drive_runtime", None)
        if runtime is not None:
            try:
                await runtime.detach_graph(manifest.graph_id)
            except BaseException:
                pass
        engine._environments.pop(manifest.graph_id, None)
        engine._topology.graphs.pop(manifest.graph_id, None)
        engine._restoring_stores.end(manifest.graph_id)
        try:
            store.close(update_status=False)
        except Exception:
            logger.warning(
                "manifest resume rollback: store close failed", exc_info=True
            )
        await asyncio.to_thread(gone.undo)
        raise


def _folder_of_session(
    manifest: _manifest.GraphManifest, created: list[Creature], began_in: str
) -> str:
    """The folder whose project the session belongs to; empty when no one folder is it.

    That is ``began_in`` while a member works there. A bud with a copy of its own counts
    for the folder it is a copy of.
    """
    folders = {item.creature_id: item.pwd for item in manifest.creatures}
    for creature in created:
        own = creature.descent.own if creature.descent is not None else None
        if own is not None and _same(folders[creature.creature_id], own.folder):
            folders[creature.creature_id] = own.stands_for
    paths = set(folders.values())
    if any(_same(began_in, path) for path in paths if began_in):
        return began_in
    if len(paths) == 1:
        return next(iter(paths))
    roots = [item for item in manifest.creatures if item.parent_creature_id is None]
    root_paths = {folders[item.creature_id] for item in roots}
    if len(root_paths) == 1:
        return next(iter(root_paths))
    privileged = {folders[item.creature_id] for item in roots if item.is_privileged}
    if len(privileged) == 1:
        return next(iter(privileged))
    # A root whose folder holds every member's folder (nested worktrees) wins.
    for item in sorted(roots, key=lambda root: not root.is_privileged):
        if all(_contains(folders[item.creature_id], other) for other in paths):
            return folders[item.creature_id]
    return ""


def _same(one: str, other: str) -> bool:
    return os.path.normcase(os.path.normpath(one)) == (
        os.path.normcase(os.path.normpath(other))
    )


def _contains(parent: str, child: str) -> bool:
    parent_key = os.path.normcase(os.path.normpath(parent))
    child_key = os.path.normcase(os.path.normpath(child))
    return child_key == parent_key or child_key.startswith(
        parent_key.rstrip(os.sep) + os.sep
    )


def _restore_meta(store: SessionStore, original: dict[str, Any]) -> None:
    """Restore metadata touched by attach/checkpoint/status publication."""
    for key, value in original.items():
        if value is _MISSING:
            store.meta.pop(key, None)
        else:
            store.meta[key] = value
