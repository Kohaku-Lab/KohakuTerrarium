"""Saved-session resume — Studio wiring layer.

Engine primitives reconstruct creatures and attach saved stores. This Studio
layer adds lifecycle metadata and returns a ``Session`` handle.
"""

import asyncio
import os
from collections.abc import Callable, Collection, Coroutine, Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import EndedMeanwhileError, SessionNotFoundError
from kohakuterrarium.session.last_run import leave_open_turns
from kohakuterrarium.session.machines.holder import (
    NODE_KEY,
    is_of_worker,
    take_from_worker,
)
from kohakuterrarium.session.migrations import discover_versions
from kohakuterrarium.session.migrations.converting import reading_first
from kohakuterrarium.session.readonly.ends import saved_event_ends
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.opening import once_open
from kohakuterrarium.session.resume.resume import _open_store_with_migration
from kohakuterrarium.session.resume.images import MissingImagesPolicy
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.session.machines.unanswered import cut_short, note_unanswered
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.session.store.workspace_move import PENDING_KEY
from kohakuterrarium.studio.node.sessions.handles import session_handle
from kohakuterrarium.studio.node.sessions.here import job_here, running_here
from kohakuterrarium.studio.persistence.resume.one_at_a_time import (
    GaveWayError,
    giving_way,
    one_resume,
)
from kohakuterrarium.studio.persistence.resume.running import running_session
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.handles import Session, now_iso as _now_iso
from kohakuterrarium.studio.sessions.left_out import known_there
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions import summary as _summary
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_last_run,
)
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.guest.seat import seat_who_asks
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import progress_sink
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.multi_node.bridges import hear_again
from kohakuterrarium.terrarium.multi_node.claims import ids_taken
from kohakuterrarium.terrarium.multi_node.record import resumed_on
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.sessions.module_defaults import guard_defaults

logger = get_logger(__name__)


async def resume_session(
    service: "TerrariumService",
    path: Path | str,
    *,
    pwd_override: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    llm: str | None = None,
    restore_runs: bool = True,
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    closed_members: Collection[str] = (),
    use_all_parts: bool = False,
) -> Session:
    """Adopt a saved session and register it with Studio lifecycle state.

    The returned handle is indistinguishable from a freshly started session to
    Studio listing and lookup APIs. With ``restore_runs``, creatures whose run
    record says ``stopped`` are stopped again after adoption. ``closed_members`` are
    creatures that may not resume in their saved folder. ``use_all_parts`` uses what
    only the file names, see :meth:`Terrarium.adopt_session`. A session that a worker ran
    before belongs to this computer from then on, under the same id. One that runs
    already, here or on a worker, stays as it is and is the answer. Who asks for a
    file while it is being resumed hears how far that is and gets its session. A file
    that somebody else is just opening is waited for. Raises
    :class:`EndedMeanwhileError` when the session is deleted or stopped meanwhile.
    """
    path = Path(path)
    # Reject missing paths before the resume layer can create an empty SQLite
    # file as a side effect of opening it.
    if not path.exists() and not discover_versions(path):
        raise SessionNotFoundError(f"Session not found: {path}")
    async with one_resume(path):
        path = await once_open(lambda: asyncio.to_thread(resolve_resume_path, path))
        if (running := await running_session(service, path)) is not None:
            return running
        return await _resume_from(
            service,
            path,
            pwd_override=pwd_override,
            workspace_overrides=workspace_overrides,
            llm=llm,
            restore_runs=restore_runs,
            missing_images=missing_images,
            image_repair_confirmation=image_repair_confirmation,
            closed_members=list(closed_members),
            use_all_parts=use_all_parts,
        )


async def _resume_from(
    service: "TerrariumService", path: Path, **asked: Any
) -> Session:
    """Resume a session that does not run; ``asked`` goes to its node as it is."""
    owner = await asyncio.to_thread(
        read_session_meta, path, keys=(NODE_KEY, PENDING_KEY)
    )
    from_worker = is_of_worker(owner)
    known = await asyncio.to_thread(saved_event_ends, path) if from_worker else None
    if from_worker:
        asked["known_parts"] = await known_there(service, path)
    connected = getattr(service, "connected_nodes", tuple)()
    cut = await asyncio.to_thread(cut_short, path, HOST_NODE, connected)
    resumed = await _unless_ended(
        job_here(
            service,
            "sessions.resume",
            path=str(path),
            **asked,
            from_worker=from_worker,
            # A move that is settled before the file is opened adds events of its own.
            ends=known if owner.get(PENDING_KEY) else None,
            cut=cut,
            apart=ids_taken(service, resumes=normalize_session_stem(path)),
        )
    )
    session = Session(**resumed)
    if from_worker:
        resumed_on(service, session.session_id, HOST_NODE, known)
    await hear_again(service)
    return session


async def _unless_ended(work: Coroutine[Any, Any, Any]) -> Any:
    """Do ``work``, a step of a resume that a deletion or a stop of the session ends."""
    try:
        return await giving_way(work)
    except GaveWayError as exc:
        raise EndedMeanwhileError(exc.how) from exc


@node_op("sessions.resume", job=True)
async def resume_on_node(
    service: Any, *, progress: Callable[..., None], **request: Any
) -> dict[str, Any]:
    """The part of :func:`resume_session` for the engine, as a job.

    A file is resumed once at a time; who comes second hears how far the first is
    and gets its session.
    """
    file = Path(request["path"])

    def report(phase: str, done: int | None, total: int | None) -> None:
        progress(phase=phase, done=done, total=total)

    with progress_sink(report):
        async with one_resume(file):
            running = running_here(service, file)
            if running is not None and running[0] in meta_for(service):
                return session_handle(as_engine(service), running[0]).to_dict()
            return await _unless_ended(once_open(lambda: _resume(service, **request)))


async def _resume(
    service: Any,
    *,
    path: str,
    pwd_override: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    llm: str | None = None,
    restore_runs: bool = True,
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    closed_members: Collection[str] = (),
    use_all_parts: bool = False,
    known_parts: Collection[str] = (),
    from_worker: bool = False,
    ends: Mapping[str, int] | None = None,
    cut: Mapping[str, Any] | None = None,
    apart: Sequence[str] = (),
) -> dict[str, Any]:
    """Adopt a saved session; no id that it gives is one of ``apart``.

    ``ends`` counts the events its worker recorded, None for those the file is opened
    with. ``cut`` tells of the machine that may have been answering then.
    """
    engine = as_engine(service)
    file = Path(path)
    if cut:
        await asyncio.to_thread(leave_open_turns, file)
    last_run = await asyncio.to_thread(_last_run_of, file) if restore_runs else {}
    if last_run and await asyncio.to_thread(live_sessions().get, file) is None:
        # It did not run when KT ended: what is cut off in it is no news.
        last_run["restart"] = ""
    options: dict[str, Any] = {}
    if closed_members:
        options["closed_members"] = closed_members
    if use_all_parts:
        options["use_all_parts"] = True
    if known_parts:
        options["known_parts"] = known_parts
    if from_worker:
        options["graph_id"] = normalize_session_stem(file)
    if defaults := await asyncio.to_thread(guard_defaults):
        options["guard_defaults"] = defaults
    with engine._recipe_identities.apart_from(apart):
        sid = await engine.adopt_session(
            file,
            pwd=pwd_override,
            workspace_overrides=workspace_overrides,
            llm=llm,
            missing_images=missing_images,
            image_repair_confirmation=image_repair_confirmation,
            io="hosted",
            **options,
        )
    # From here on it runs: who cancels this finds a session that can be stopped.
    return await finish_owned(
        _register(
            service,
            sid,
            file,
            ends=ends if from_worker else None,
            from_worker=from_worker,
            cut=cut,
            last_run=last_run,
            restore_runs=restore_runs,
        )
    )


def _last_run_of(file: Path) -> dict[str, Any]:
    with reading_first(file):
        return read_last_run(file)


async def _register(
    service: Any,
    sid: str,
    file: Path,
    *,
    ends: Mapping[str, int] | None,
    from_worker: bool,
    cut: Mapping[str, Any] | None,
    last_run: dict[str, Any],
    restore_runs: bool,
) -> dict[str, Any]:
    """Make an adopted session one of Studio, as :func:`_resume` was asked to."""
    engine = as_engine(service)
    _drop_replay_history(engine, sid)

    # Lifecycle registries must contain resumed graphs so listing and lookup
    # treat them like newly started sessions.
    store = engine._session_stores.get(sid)
    if from_worker and store is not None:
        await store.run(take_from_worker, store.meta, ends or store.opened_ends)
        if cut:
            await store.run(note_unanswered, store, **cut)
    meta = await store.run(store.load_meta) if store is not None else {}
    kind = _resolve_session_kind(meta)
    members = [{"name": creature.name} for creature in graph_members(engine, sid)]
    meta_for(service)[sid] = {
        "kind": kind,
        "name": name_in_meta(meta, sid, creatures=members),
        "config_path": meta.get("config_path", ""),
        "pwd": meta.get("pwd", os.getcwd()),
        "created_at": _now_iso(),
        "has_root": kind == "terrarium" and _graph_has_recipe_root(engine, sid),
        "resumed_from": str(file),
    }
    # Before the row of the list, which is made of what this writes.
    _live.track(engine)
    _index_hooks.follow(engine)
    if store is not None:
        if restore_runs:
            await store.run(store.touch)
        stores_for(service)[sid] = store
        await asyncio.to_thread(_index_hooks.attach, sid, store)
    _summary.track(engine)
    if last_run:
        await apply_run_classes(engine, sid, **last_run, nudge=False, send_inputs=False)

    await seat_who_asks(engine, sid)
    logger.info(
        "Resumed session registered with studio",
        session_id=sid,
        kind=kind,
        path=str(file),
    )
    return session_handle(engine, sid).to_dict()


def _drop_replay_history(engine, sid: str) -> None:
    """Release the history a resumed creature holds for a terminal front end.

    Studio clients page history from the session store, so nothing reads it.
    """
    for cid in engine.get_graph(sid).creature_ids:
        try:
            creature = engine.get_creature(cid)
        except KeyError:
            continue
        agent = getattr(creature, "agent", None)
        if agent is not None:
            agent._pending_resume_events = None


def _graph_has_recipe_root(engine, sid: str) -> bool:
    """Whether the resumed graph holds the privileged creature a recipe ``root:`` builds."""
    for cid in engine.get_graph(sid).creature_ids:
        try:
            creature = engine.get_creature(cid)
        except KeyError:
            continue
        if creature.name == "root" and getattr(creature, "is_privileged", False):
            return True
    return False


def _resolve_session_kind(meta: dict) -> str:
    """Classify the resumed graph from its final recorded shape.

    Non-terrarium configs are creatures. A terrarium that ended with at most
    one agent is also surfaced as a creature so UI routing and hot-plug behavior
    match the graph being restored.
    """
    if meta.get("config_type") != "terrarium":
        return "creature"
    agents = meta.get("agents") or []
    if isinstance(agents, list) and len(agents) <= 1:
        # Final graph shape takes precedence over the original config type.
        return "creature"
    return "terrarium"


def open_store(path: Path | str):
    """Open a saved-session store with automatic format migration."""
    return _open_store_with_migration(path)
