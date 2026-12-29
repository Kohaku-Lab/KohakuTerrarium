"""Restore saved creatures and their state into a Terrarium graph.

Studio adds lifecycle bookkeeping and HTTP/CLI orchestration above this layer.
"""

import asyncio
import os
from copy import deepcopy
from collections.abc import Collection, Mapping
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
import kohakuterrarium.terrarium.graph.manifest as _manifest
import kohakuterrarium.terrarium.graph.snapshot as _topo_snap
import kohakuterrarium.terrarium.resume.workspace as _workspace
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.builtins.outputs.none import NoneOutput, leave_terminal
from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.conversation.file_note import GOES_ON_HERE
from kohakuterrarium.session.last_run import leave_open_turns
from kohakuterrarium.session.own.resuming import (
    Asked,
    building_known,
    known_of,
    legacy_folder,
    readable,
)
from kohakuterrarium.session.machines.holder import (
    HOST_NODE,
    NODE_KEY,
    is_of_worker,
    take_from_worker,
)
from kohakuterrarium.session.readonly.ends import saved_event_ends
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.images import (
    MissingImagesPolicy,
    apply_resume_image_policy,
)
from kohakuterrarium.session.resume.kept import bring_up_to_date
from kohakuterrarium.session.readonly.target import (
    active_resume_graph,
    resolve_resume_path,
)
from kohakuterrarium.session.resume.resume import (
    SavedConversation,
    _open_store_with_migration,
    detect_session_type,
    model_to_build,
    preflight_legacy_workspace,
)
from kohakuterrarium.session.repair.note import add_file_note
from kohakuterrarium.session.resume.async_flow import (
    inject_saved_state_async,
    resume_agent_async,
)
from kohakuterrarium.session.run_state import LIFECYCLE_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.session.store.workspace_move import (
    PENDING_KEY,
    read_resume_workspace_meta,
    settle_stopped_path,
)
from kohakuterrarium.session.machines.unanswered import cut_short, note_unanswered
from kohakuterrarium.terrarium.config import TerrariumConfig, load_terrarium_config
from kohakuterrarium.terrarium.creature.host import (
    Creature,
    _safe_creature_id,
    check_io,
)
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.creature.pearls import delete_hidden_pearls
from kohakuterrarium.terrarium.graph.attendance import forget_attendance
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.terrarium.resume.later import left_for_later, wait_again
from kohakuterrarium.terrarium.resume.lost_manifest import (
    read_unread_recipe,
    rebuild_lost_manifest,
)
from kohakuterrarium.terrarium.resume.manifest import (
    resume_manifest_into_engine as _resume_manifest_into_engine,
    schedule_drive_reconcile as _schedule_drive_reconcile,
)
from kohakuterrarium.terrarium.resume.not_restored import tell_left_out
from kohakuterrarium.terrarium.session.autosession import sweep_session_dir
from kohakuterrarium.terrarium.resume.workspace_move import (
    preview_workspace_move,
    settle_saved_move,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import reporter
from kohakuterrarium.utils.config_dir import is_folder

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)
_MISSING = object()


def _mark_conversation_open(store: SessionStore) -> None:
    """Persist the UI lifecycle marker when the store supports it."""
    setter = getattr(store, "set_conversation_open", None)
    if callable(setter):
        setter(True)


def _finish_conversation_resume(store: SessionStore) -> None:
    """Persist UI lifecycle state only after runtime adoption succeeds."""
    _mark_conversation_open(store)
    store.update_status("running")
    checkpoint = getattr(store, "checkpoint", None)
    if callable(checkpoint):
        checkpoint()


def prepare_resume_workspace(
    store: SessionStore | str | Path,
    *,
    pwd: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    closed_members: Collection[str] = (),
) -> "_workspace.WorkspaceResumePlan | None":
    """Read and validate workspace state without opening a writer/runtime.

    ``closed_members`` are creatures that may not resume in their saved folder.
    """
    if pwd is not None and workspace_overrides:
        raise ValueError("pwd and workspace_overrides are mutually exclusive")
    path = resolve_resume_path(_resolve_store_path(store))
    meta = read_resume_workspace_meta(
        path, preview=preview_workspace_move, reader=read_session_meta
    )
    resume_state = meta.get("workspace_resume_state")
    if (
        isinstance(resume_state, Mapping)
        and resume_state.get("status") == "partial_dirty"
    ):
        raise SessionNotResumableError(
            "Session has an incomplete workspace rollback and must be repaired"
        )
    raw_manifest = meta.get(_manifest.MANIFEST_KEY)
    if raw_manifest is None:
        pending = meta.get(PENDING_KEY)
        if pwd is None and pending and pending == meta.get("pwd"):
            pwd = pending
        preflight_legacy_workspace(path, pwd)
        return None
    manifest = _manifest.parse_manifest(raw_manifest)
    replacements = workspace_overrides
    if pwd is not None:
        replacements = {item.creature_id: pwd for item in manifest.creatures}
    return _workspace.plan_workspace_resume(
        manifest,
        replacements,
        allow_valid_targets=pwd is not None,
        closed_members=closed_members,
        unread=_workspace.folders_not_asked(path, meta),
    )


async def resume_new_engine(
    engine_cls: type["Terrarium"],
    store: SessionStore | str | Path,
    *,
    pwd: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    llm: Any = None,
    drive_config: Any = None,
    drive_registrations: tuple[Any, ...] | list[Any] | None = None,
    drive_store: Any = None,
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    io: str = "none",
    use_all_parts: bool = False,
    guard_defaults: Mapping[str, Any] | None = None,
) -> "Terrarium":
    """Preflight, construct, and adopt into a fresh engine.

    The copy of a session that a worker ran belongs to this computer from then on.
    """
    check_io(io)
    path = await asyncio.to_thread(resolve_resume_path, _resolve_store_path(store))
    await asyncio.to_thread(
        prepare_resume_workspace,
        path,
        pwd=pwd,
        workspace_overrides=workspace_overrides,
    )
    if isinstance(store, SessionStore):
        await asyncio.to_thread(store.close, update_status=False)
    saved = await asyncio.to_thread(
        read_session_meta, path, keys=(NODE_KEY, PENDING_KEY)
    )
    from_worker = is_of_worker(saved)
    ends = None
    if from_worker and saved.get(PENDING_KEY):
        # A move that is settled before the file is opened adds events of its own.
        ends = await asyncio.to_thread(saved_event_ends, path)
    cut = await asyncio.to_thread(cut_short, path, HOST_NODE)
    if cut:
        await asyncio.to_thread(leave_open_turns, path)
    engine = engine_cls(
        pwd=pwd,
        drive_config=drive_config,
        drive_registrations=drive_registrations,
        drive_store=drive_store,
    )
    engine._running = True
    try:
        resume_kwargs = {
            "pwd": pwd,
            "llm": llm,
            "missing_images": missing_images,
            "image_repair_confirmation": image_repair_confirmation,
            "io": io,
            "use_all_parts": use_all_parts,
            "guard_defaults": guard_defaults,
        }
        if workspace_overrides is not None:
            resume_kwargs["workspace_overrides"] = workspace_overrides
        graph_id = await resume_into_engine(engine, path, **resume_kwargs)
        if from_worker:
            store = engine._session_stores[graph_id]
            await store.run(_take_over, store, ends)
            if cut:
                await _note_what_is_there(engine, store, cut)
        engine._runtime_prompt.attach()
    except BaseException:
        await engine.shutdown()
        raise
    tell_left_out(engine.list_creatures())
    return engine


def _take_over(store: SessionStore, ends: Mapping[str, int] | None) -> None:
    """Have the file say that the session goes on here, not how it ran on its worker.

    ``ends`` counts the events of the worker, None for those the file was opened with.
    """
    take_from_worker(store.meta, ends or store.opened_ends)
    store.meta.pop(LIFECYCLE_KEY, None)


async def _note_what_is_there(
    engine: "Terrarium", store: SessionStore, cut: Mapping[str, Any]
) -> None:
    """Note where the session was running, and the questions left open there.

    The terminal that shows the history next shows the notes too.
    """
    creatures = sorted(engine.list_creatures(), key=lambda one: not one.is_privileged)
    noted = {record_key(one) for one in creatures[:1]}
    for name in noted:
        there = partial(add_file_note, agent=name, machine=cut["machine"])
        await store.run(there, store, GOES_ON_HERE)
    noted.update(await store.run(note_unanswered, store, **cut))
    for creature in creatures:
        name = record_key(creature)
        if name in noted:
            creature.agent._defer_resume_events(
                partial(store.get_resumable_events, name)
            )


async def resume_into_engine(
    engine: "Terrarium",
    store: SessionStore | str | Path,
    *,
    pwd: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    llm: Any = None,
    prepared_workspace: "_workspace.WorkspaceResumePlan | None" = None,
    io: str = "none",
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    graph_id: str | None = None,
    closed_members: Collection[str] = (),
    use_all_parts: bool = False,
    known_parts: Collection[str] = (),
    guard_defaults: Mapping[str, Any] | None = None,
) -> str:
    """Adopt a saved session into ``engine`` and return its graph ID.

    One that runs in ``engine`` already stays as it is, and its graph is the answer.
    ``graph_id`` is the ID to use unless another live graph has it. The saved
    folders of ``closed_members`` may not be used and need a replacement.
    What only its file names, and nothing here, is left out unless ``use_all_parts``;
    ``known_parts`` are the fingerprints of parts that another machine knows, and
    ``guard_defaults`` what the user has new creatures start with, by plugin.
    """
    check_io(io)
    if pwd is not None and workspace_overrides:
        raise ValueError("pwd and workspace_overrides are mutually exclusive")
    asked = Asked(use_all_parts, known_parts, guard_defaults)
    await asyncio.to_thread(sweep_session_dir, engine)
    path = _resolve_store_path(store)
    path = await asyncio.to_thread(resolve_resume_path, path)
    active = active_resume_graph(engine, path)
    if active is not None:
        if pwd is not None or workspace_overrides or llm is not None:
            logger.info("session runs already, with its own settings", graph_id=active)
        return active
    if isinstance(store, SessionStore):
        store.close(update_status=False)
    media_kwargs = {
        "missing_images": missing_images,
        "image_repair_confirmation": image_repair_confirmation,
    }
    # It may change the team, which is read next.
    await asyncio.to_thread(bring_up_to_date, path)
    meta = await asyncio.to_thread(read_session_meta, path)
    if meta.get(PENDING_KEY):
        await settle_stopped_path(path, settle_saved_move)
        meta = await asyncio.to_thread(read_session_meta, path)
    # Before a creature runs: what one takes is kept as all that waits.
    left = await asyncio.to_thread(left_for_later, path)
    # None is the checkpoint tombstone — legacy resume, not a manifest.
    dirty_state = meta.get("workspace_resume_state")
    if isinstance(dirty_state, dict) and dirty_state.get("status") == "partial_dirty":
        raise SessionNotResumableError(
            "Session has an incomplete workspace rollback and must be repaired before resume"
        )
    raw_manifest = meta.get(_manifest.MANIFEST_KEY)
    known = await asyncio.to_thread(known_of, path, meta, asked)
    if raw_manifest is None and await rebuild_lost_manifest(path, meta, known):
        path = await asyncio.to_thread(resolve_resume_path, path)
        meta = await asyncio.to_thread(read_session_meta, path)
        raw_manifest = meta.get(_manifest.MANIFEST_KEY)
    elif raw_manifest is not None and await read_unread_recipe(
        path, meta, known, must=asked.everything
    ):
        meta = await asyncio.to_thread(read_session_meta, path)
        raw_manifest = meta.get(_manifest.MANIFEST_KEY)
    if raw_manifest is not None:
        manifest = _manifest.parse_manifest(raw_manifest)
        replacements = workspace_overrides
        if pwd is not None:
            if workspace_overrides:
                raise ValueError(
                    "pwd and workspace_overrides are mutually exclusive; "
                    "pwd is the explicit whole-team compatibility override"
                )
            replacements = {item.creature_id: pwd for item in manifest.creatures}
        # Preflight may have targeted a now-retired file. Always rebuild the
        # plan from the canonical file rather than reuse an unbound old plan.
        workspace_plan = _workspace.plan_workspace_resume(
            manifest,
            replacements,
            allow_valid_targets=pwd is not None,
            closed_members=closed_members,
            unread=await asyncio.to_thread(_workspace.folders_not_asked, path, meta),
        )
        resumed = await _resume_manifest_into_engine(
            engine,
            path,
            workspace_plan,
            replacements=replacements,
            allow_valid_targets=pwd is not None,
            closed_members=closed_members,
            llm=llm,
            io=io,
            graph_id=graph_id,
            asked=asked,
            **media_kwargs,
        )
        if resumed is not None:
            await wait_again(engine, resumed, left)
            return resumed
        # Tombstoned between the read-only probe and writer-lock revalidation.
    await asyncio.to_thread(preflight_legacy_workspace, path, pwd)
    session_type = await asyncio.to_thread(detect_session_type, path)
    stays_out_of = ""
    if pwd is None:
        named = str(meta.get("pwd") or "")
        pwd = await asyncio.to_thread(legacy_folder, path, named, known)
        stays_out_of = named if pwd is not None else ""
    resumes = {
        "agent": _resume_agent_into_engine,
        "terrarium": _resume_terrarium_into_engine,
    }
    if session_type in resumes:
        with building_known(known):
            resumed = await resumes[session_type](
                engine,
                path,
                pwd=pwd,
                stays_out_of=stays_out_of,
                llm=llm,
                io=io,
                graph_id=graph_id,
                **media_kwargs,
            )
        await wait_again(engine, resumed, left)
        return resumed
    raise SessionNotResumableError(f"Unknown saved-session type: {session_type!r}")


def _tell_left_out(creature: Creature, stays_out_of: str) -> None:
    """Have a creature know what of its session it goes without."""
    agent = creature.agent
    if stays_out_of:
        agent.left_out.stay_out_of(stays_out_of, creature.build_pwd)
    agent.left_out.tell_model(agent)


def _resolve_store_path(store: SessionStore | str | Path) -> Path:
    if isinstance(store, SessionStore):
        # SessionStore exposes ``path`` (set in __init__) — fall back
        # to ``str(store)`` only if the attribute is missing on a future
        # store implementation.
        return Path(getattr(store, "path", str(store)))
    return Path(str(store))


def _legacy_workspace_snapshot(store: SessionStore) -> dict[str, object] | None:
    meta = getattr(store, "meta", None)
    if not hasattr(meta, "get"):
        return None
    snapshot: dict[str, object] = {}
    for key in (_manifest.MANIFEST_KEY, _topo_snap.META_KEY, "pwd"):
        value = meta.get(key, _MISSING)
        snapshot[key] = value if value is _MISSING else deepcopy(value)
    return snapshot


def _restore_legacy_workspace(
    store: SessionStore,
    original: dict[str, object],
    error: BaseException,
) -> None:
    """Restore legacy workspace metadata or mark the store fail-closed."""
    rollback_errors: list[str] = []
    for key in (_manifest.MANIFEST_KEY, _topo_snap.META_KEY, "pwd"):
        try:
            value = original[key]
            if value is _MISSING:
                store.meta.pop(key, None)
            else:
                store.meta[key] = deepcopy(value)
        except BaseException as rollback_error:
            rollback_errors.append(f"{key}: {rollback_error}")
            logger.exception(
                "Legacy workspace metadata rollback failed",
                field=key,
            )
    if rollback_errors:
        try:
            store.meta["workspace_resume_state"] = {
                "status": "partial_dirty",
                "error": str(error),
                "rollback_error": "; ".join(rollback_errors),
            }
        except BaseException:
            logger.exception("Unable to persist legacy workspace resume dirty marker")


async def _resume_agent_into_engine(
    engine: "Terrarium",
    path: Path,
    *,
    pwd: str | None,
    stays_out_of: str = "",
    llm: Any,
    io: str = "none",
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    graph_id: str | None = None,
) -> str:
    """Standalone-agent resume: rebuild Agent, wrap, adopt, attach.

    ``io`` means what it means for ``engine.add_creature``: with the default
    the rebuilt agent is driven through the engine's wiring / attach WebSocket
    and its config's own input loop does not run.
    """
    # session.resume_async.resume_agent_async does the heavy lifting: opens
    # store with migration, rebuilds Agent from the saved config, injects
    # every state slot on the store's affinity thread, and calls
    # agent.attach_session_store(store). Its own handler closes the store if
    # the rebuild fails; the guard below covers the adopt-into-engine steps
    # that run after it returns.
    agent, store = await resume_agent_async(
        path,
        pwd_override=pwd,
        io_mode=None,
        llm=llm,
        input_module=None if io == "config" else NoneInput(),
        output_module=NoneOutput() if io == "headless" else None,
        mark_conversation_open=False,
        missing_images=missing_images,
        image_repair_confirmation=image_repair_confirmation,
    )
    if io == "hosted":
        leave_terminal(agent.output_router)
    created: list[str] = []
    graph: GraphTopology | None = None
    original_workspace = _legacy_workspace_snapshot(store)
    workspace_publish_started = False
    try:
        if llm:
            agent._llm_spec = None
        meta = getattr(store, "meta", {})
        snapshot = meta.get("config_snapshot") if hasattr(meta, "get") else None
        if snapshot is None:
            try:
                snapshot = pack_agent_config(agent.config)
            except (AttributeError, TypeError):
                snapshot = {"name": agent.config.name}
        saved_or_default_pwd = str(
            pwd or (meta.get("pwd") if hasattr(meta, "get") else None) or os.getcwd()
        )
        effective_pwd = (
            str(
                Path(
                    getattr(getattr(agent, "executor", None), "_working_dir", None)
                    or saved_or_default_pwd
                )
                .expanduser()
                .resolve()
            )
            if pwd is not None
            else saved_or_default_pwd
        )
        creature_obj = Creature(
            creature_id=_safe_creature_id(agent.config.name),
            name=agent.config.name,
            agent=agent,
            config=agent.config,
            config_snapshot=snapshot,
            source_ref=(
                (meta.get("config_path") or None) if hasattr(meta, "get") else None
            ),
            build_pwd=effective_pwd,
        )
        _tell_left_out(creature_obj, stays_out_of)
        # ``session=False``: the SAVED store attaches below — autosession
        # minting a fresh sibling file here would orphan it on disk.
        # ``start=False``: ``add_creature`` inserts into the topology +
        # ``_creatures`` before awaiting startup, so the id must be
        # recorded at insertion — a start failure would else leave the
        # creature adopted but absent from the rollback list.
        graph = _reserve_graph(engine, graph_id)
        creature = await engine.add_creature(
            creature_obj, graph=graph, start=False, session=False
        )
        created.append(creature.creature_id)

        # Attach at graph level. ``Agent.attach_session_store`` is
        # idempotent for the same store, so this updates graph bookkeeping
        # without adding a duplicate SessionOutput sink. Resume OPENED this
        # store — register it as engine-owned so shutdown closes it (a
        # leaked writer lock blocks any later adopt of the same file).
        with _checkpoint.suppress(engine):
            await engine.attach_session(creature.graph_id, store)
        engine._owned_sessions.add(creature.graph_id)

        await creature.start()
        # The restoration barrier gates Drive reconciliation. The session store
        # and Drive repository are already attached, so persisted Drives
        # redeliver only after startup settles.
        _schedule_drive_reconcile(engine, creature)
        if pwd is not None and hasattr(store, "meta"):
            workspace_publish_started = True
            store.meta["pwd"] = stays_out_of or effective_pwd
        workspace_publish_started = True
        await _checkpoint.save_beside(engine, creature.graph_id)
        if not await _checkpoint.checkpoint(engine, creature.graph_id):
            raise SessionNotResumableError(
                "Workspace resume checkpoint did not persist a valid graph manifest"
            )
        _finish_conversation_resume(store)
        await delete_hidden_pearls([creature], store)

        logger.info(
            "Agent session resumed into engine",
            session_id=creature.graph_id,
            creature_id=creature.creature_id,
            path=str(path),
        )
        return creature.graph_id
    except BaseException as exc:
        if workspace_publish_started and original_workspace is not None:
            _restore_legacy_workspace(store, original_workspace, exc)
        await _rollback_failed_adoption(engine, store, created, graph)
        raise


async def _resume_terrarium_into_engine(
    engine: "Terrarium",
    path: Path,
    *,
    pwd: str | None,
    stays_out_of: str = "",
    llm: Any = None,
    io: str = "none",
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    graph_id: str | None = None,
) -> str:
    """Multi-creature recipe resume: rebuild graph, inject per-creature."""
    store = await open_owned_store(_open_store_with_migration, path, writer_lock=True)
    # ``apply_recipe`` appends every creature it adds here, so a failure
    # rolls back exactly this adoption's creatures — never one a
    # concurrent task added meanwhile.
    created: list[str] = []
    graph: GraphTopology | None = None
    try:
        read = await store.run(
            apply_resume_image_policy,
            store,
            missing_images,
            confirmation=image_repair_confirmation,
            progress=reporter(),
        )
        graph = _reserve_graph(engine, graph_id)
        return await _resume_terrarium_body(
            engine,
            path,
            store,
            created,
            graph=graph,
            pwd=pwd,
            stays_out_of=stays_out_of,
            llm=llm,
            io=io,
            read=read,
        )
    except BaseException:
        await _rollback_failed_adoption(engine, store, created, graph)
        raise


async def _resume_terrarium_body(
    engine: "Terrarium",
    path: Path,
    store: SessionStore,
    created: list[str],
    *,
    graph: GraphTopology | None = None,
    pwd: str | None,
    stays_out_of: str = "",
    llm: Any = None,
    io: str = "none",
    read: dict[str, SavedConversation],
) -> str:
    """Rebuild + rehydrate the terrarium graph from an already-open store.

    Split out of :func:`_resume_terrarium_into_engine` so the caller can
    guard the whole flow with one close-and-rollback handler.  ``created``
    accumulates the ids of the creatures this adoption adds.
    """
    meta = store.load_meta()
    original_workspace = _legacy_workspace_snapshot(store)
    workspace_publish_started = False
    requested_pwd = pwd
    config_path = meta.get("config_path", "")
    if not config_path:
        raise SessionNotResumableError("Saved terrarium has no config_path in metadata")
    if not readable(config_path):
        raise SessionNotResumableError(
            f"The recipe of this session is on another computer: {config_path}. "
            "Resume it with everything it names to have KT read it there."
        )

    # ``pwd`` flows into ``apply_recipe`` for per-creature workspaces;
    # resume must not change the process-wide working directory.
    saved_pwd = meta.get("pwd")
    pwd = pwd or saved_pwd
    if not (pwd and is_folder(pwd)):
        source = "override" if pwd != saved_pwd else "saved"
        raise SessionNotResumableError(
            f"The {source} working directory is missing or invalid: {pwd!r}. "
            "Choose a replacement directory or open the session history."
        )
    if requested_pwd is not None:
        pwd = str(Path(pwd).expanduser().resolve())

    config = load_terrarium_config(config_path)
    if llm is None:
        config = await store.run(_with_saved_models, config, store)

    # Build the topology via the engine — creates every creature and
    # wires channels, but ``start=False``: a started creature schedules
    # its input drive and startup triggers immediately, which would run
    # against an EMPTY conversation before the saved state lands. The
    # per-creature start happens below, after injection.
    #
    # ``session=False``: the SAVED store attaches below.  Under
    # autosession (``Terrarium(session_dir=...)`` — every API-server
    # engine) ``apply_recipe`` would otherwise mint a fresh
    # ``<new_gid>.kohakutr`` that the saved-store attach immediately
    # orphans: an empty ghost file stuck at ``status="running"`` in
    # the saved-session list, plus a leaked open handle.  Mirrors the
    # ``session=False`` in ``_resume_agent_into_engine``.
    graph = await engine.apply_recipe(
        config,
        graph=graph,
        pwd=pwd,
        llm=llm,
        session=False,
        start=False,
        created_ids=created,
        io=io,
    )
    sid = graph.graph_id
    if llm is not None:
        for cid in created:
            creature = engine.get_creature(cid)
            creature.agent._llm_spec = None

    # Per-creature state injection.
    #
    # Resolve each rebuilt creature to its *saved* runtime name. Saved
    # events are keyed by ``<saved_name>:e:<id>``, but ``apply_recipe``
    # may have produced a creature whose current ``config.name`` does
    # not match that key (the fresh build can re-roll random suffixes,
    # or the saved recipe stored an explicit per-creature name that the
    # rebuild collapsed to the config default). Match in this order:
    #
    #   1. fresh name already exists in the saved agents list;
    #   2. otherwise consume the next unused saved name positionally.
    #
    # Without this we'd inject under the fresh name and recover zero
    # events. Same root cause as the creature-resume bug fixed in
    # ``session.resume.align_agent_name``.
    saved_agents = list(meta.get("agents") or [])
    saved_set = set(saved_agents)
    consumed: set[str] = set()
    for cid in graph.creature_ids:
        try:
            creature = engine.get_creature(cid)
        except KeyError:
            continue
        fresh = creature.agent.config.name
        if fresh in saved_set and fresh not in consumed:
            agent_name = fresh
        else:
            # Pull the next saved name we haven't consumed yet.
            agent_name = next(
                (n for n in saved_agents if n not in consumed),
                fresh,
            )
        consumed.add(agent_name)
        await inject_saved_state_async(
            creature.agent,
            store,
            agent_name,
            read.pop(agent_name, None),
            keep_model=llm is not None,
        )
        # ``inject_saved_state`` aligns ``agent.config.name``; mirror
        # the saved name onto the Creature wrapper too so chat-history
        # lookups (which key off ``creature.name``) hit the same
        # namespace as the events we just injected.
        creature.name = agent_name
        if creature.config is not None:
            creature.config.name = agent_name
        _tell_left_out(creature, stays_out_of)
        creature.agent.attach_session_store(store)

    # Attach at graph level. Each creature was already attached just
    # above, but ``Agent.attach_session_store`` is idempotent for the
    # same store so this preserves graph/session bookkeeping safely.
    # Must precede the topology replay — the replay reads
    # ``runtime_topology`` off the engine-attached store. Resume OPENED
    # this store — register it as engine-owned so shutdown closes it.
    with _checkpoint.suppress(engine):
        await engine.attach_session(sid, store)
    engine._owned_sessions.add(sid)

    # Replay runtime topology mutations on top of the recipe-rebuilt
    # graph BEFORE anything starts: any channel the user added via
    # ``service.add_channel`` / any wire from ``service.connect`` after
    # the original spawn lives in ``meta["runtime_topology"]``. A
    # startup trigger must see the restored channels + wires, not the
    # bare recipe topology.
    await _topo_snap.replay(engine, sid)
    forget_attendance(engine.get_graph(sid))

    # Saved state, session, and topology are in — NOW the creatures may
    # start (startup triggers and inbound input see the restored
    # conversation and graph, not the bare recipe).
    for cid in graph.creature_ids:
        try:
            creature = engine.get_creature(cid)
        except KeyError:
            continue
        await creature.start()
        # The restoration barrier gates Drive reconciliation. The session and
        # Drive repository are attached above, so persisted Drives redeliver
        # only once each creature's startup settles.
        _schedule_drive_reconcile(engine, creature)

    try:
        if requested_pwd is not None:
            workspace_publish_started = True
            store.meta["pwd"] = stays_out_of or pwd
        if sid in engine._topology.graphs:
            workspace_publish_started = True
            await _checkpoint.save_beside(engine, sid)
            if not await _checkpoint.checkpoint(engine, sid):
                raise SessionNotResumableError(
                    "Workspace resume checkpoint did not persist a valid graph manifest"
                )
        _finish_conversation_resume(store)
        members = [c for c in engine.list_creatures() if c.graph_id == sid]
        await delete_hidden_pearls(members, store)
    except BaseException as exc:
        if workspace_publish_started and original_workspace is not None:
            _restore_legacy_workspace(store, original_workspace, exc)
        raise
    logger.info(
        "Terrarium session resumed into engine",
        session_id=sid,
        path=str(path),
        creatures=len(graph.creature_ids),
    )
    return sid


def _with_saved_models(config: TerrariumConfig, store: SessionStore) -> TerrariumConfig:
    """``config`` where each member that its recipe or the default model would now give to
    another program, or to KT, names the model it was on (requires blocking)."""

    def with_model(member: Any, name: str) -> Any:
        data = member.config_data
        built = build_agent_config(data, member.base_dir, place=member.place)
        model = model_to_build(store, name, built)
        if model is None:
            return member
        controller = {**(data.get("controller") or {}), "llm": model, "provider": ""}
        return replace(member, config_data={**data, "controller": controller})

    root = config.root
    return replace(
        config,
        creatures=[with_model(one, one.name) for one in config.creatures],
        root=with_model(root, "root") if root is not None else None,
    )


def _reserve_graph(engine: "Terrarium", graph_id: str | None) -> GraphTopology | None:
    """An empty graph with the requested id; None leaves the id to the engine."""
    if not graph_id or graph_id in engine._topology.graphs:
        return None
    return engine._create_restore_graph(graph_id)


async def _rollback_failed_adoption(
    engine: "Terrarium",
    store: SessionStore,
    created_ids: list[str],
    graph: GraphTopology | None = None,
) -> None:
    """Best-effort undo of a partial session adoption.

    Detaches ``store`` from the engine by identity FIRST so the creature
    removals below don't run split coordination against it, removes only
    the creatures this adoption created (by exact id, so a creature a
    concurrent task added mid-adoption is never touched), then closes the
    store to release its writer lock.  A ``graph`` reserved for the
    adoption goes once it is empty; other graphs are left untouched.
    """
    for gid, s in list(engine._session_stores.items()):
        if s is store:
            engine._session_stores.pop(gid, None)
            engine._owned_sessions.discard(gid)
    for cid in created_ids:
        if cid not in engine._creatures:
            continue
        try:
            await engine.remove_creature(cid)
        except Exception:
            logger.warning(
                "resume rollback: remove_creature failed",
                creature_id=cid,
                exc_info=True,
            )
    if graph is not None and not graph.creature_ids:
        if engine._topology.graphs.get(graph.graph_id) is graph:
            engine._topology.graphs.pop(graph.graph_id)
            engine._environments.pop(graph.graph_id, None)
    try:
        store.close(update_status=False)
    except Exception:
        logger.warning("resume rollback: store close failed", exc_info=True)
