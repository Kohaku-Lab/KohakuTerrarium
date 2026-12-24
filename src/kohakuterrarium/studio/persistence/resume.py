"""Saved-session resume — Studio wiring layer.

Engine primitives reconstruct creatures and attach saved stores. This Studio
layer adds lifecycle metadata and returns a ``Session`` handle.
"""

import asyncio
import os
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from weakref import WeakValueDictionary

from kohakuterrarium.errors import SessionNotFoundError
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.last_run import leave_open_turns
from kohakuterrarium.session.machines import is_of_worker, take_from_worker
from kohakuterrarium.session.migrations import discover_versions
from kohakuterrarium.session.readonly.ends import saved_event_ends
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.resume import _open_store_with_migration
from kohakuterrarium.session.resume.images import MissingImagesPolicy
from kohakuterrarium.session.resume.target import resolve_resume_path
from kohakuterrarium.session.unanswered import cut_short, note_unanswered
from kohakuterrarium.studio.node.sessions.handles import session_handle
from kohakuterrarium.studio.node.sessions.here import job_here, running_here
from kohakuterrarium.studio.persistence.running import running_session
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.handles import Session, now_iso as _now_iso
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions import summary as _summary
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_run_classes,
    read_waiting_inputs,
)
from kohakuterrarium.studio.sessions.naming import name_in_meta
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import progress_sink, reporter
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.multi_node.bridges import hear_again
from kohakuterrarium.terrarium.multi_node.claims import ids_taken
from kohakuterrarium.terrarium.multi_node.record import resumed_on
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.studio._runtime import as_engine

logger = get_logger(__name__)


class _FileResumes:
    """The resumes of one session file: one at a time, heard by all who wait for it."""

    def __init__(self) -> None:
        self.turn = asyncio.Lock()
        self._listeners: list[Callable[..., None]] = []
        self._last: dict[str, Any] | None = None

    def report(self, phase: str, done: int | None, total: int | None) -> None:
        self._last = {"phase": phase, "done": done, "total": total}
        for tell in tuple(self._listeners):
            tell(**self._last)

    @contextmanager
    def heard_by(self, tell: Callable[..., None]) -> Iterator[None]:
        """Tell ``tell`` where the running resume is, now and as it goes on."""
        self._listeners.append(tell)
        if self._last is not None:
            tell(**self._last)
        try:
            yield
        finally:
            self._listeners.remove(tell)


# By session file: what is asked for here, and what the engine is resuming.
_asked: WeakValueDictionary[str, _FileResumes] = WeakValueDictionary()
_resuming: WeakValueDictionary[str, _FileResumes] = WeakValueDictionary()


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
) -> Session:
    """Adopt a saved session and register it with Studio lifecycle state.

    The returned handle is indistinguishable from a freshly started session to
    Studio listing and lookup APIs. With ``restore_runs``, creatures whose run
    record says ``stopped`` are stopped again after adoption. ``closed_members`` are
    creatures that may not resume in their saved folder. A session that a worker ran
    before belongs to this computer from then on, under the same id. One that runs
    already, here or on a worker, stays as it is and is the answer. Who asks for a
    file while it is being resumed hears how far that is and gets its session.
    """
    resumes = _asked.setdefault(session_key(path), _FileResumes())
    with resumes.heard_by(reporter()), progress_sink(resumes.report):
        async with resumes.turn:
            return await _resume_file(
                service,
                Path(path),
                restore_runs=restore_runs,
                closed_members=closed_members,
                pwd_override=pwd_override,
                workspace_overrides=workspace_overrides,
                llm=llm,
                missing_images=missing_images,
                image_repair_confirmation=image_repair_confirmation,
            )


async def _resume_file(
    service: "TerrariumService",
    path: Path,
    *,
    closed_members: Collection[str],
    **options: Any,
) -> Session:
    """Resume the session of ``path`` with the ``options`` of its caller."""
    # Reject missing paths before the resume layer can create an empty SQLite
    # file as a side effect of opening it.
    if not path.exists() and not discover_versions(path):
        raise SessionNotFoundError(f"Session not found: {path}")
    path = await asyncio.to_thread(resolve_resume_path, path)
    if (running := await running_session(service, path)) is not None:
        return running
    owner = await asyncio.to_thread(read_session_meta, path, keys=("on_node",))
    from_worker = is_of_worker(owner)
    known = await asyncio.to_thread(saved_event_ends, path) if from_worker else None
    connected = getattr(service, "connected_nodes", tuple)()
    cut = await asyncio.to_thread(cut_short, path, HOST_NODE, connected)
    resumed = await job_here(
        service,
        "sessions.resume",
        path=str(path),
        **options,
        closed_members=list(closed_members),
        from_worker=from_worker,
        ends=known,
        cut=cut,
        apart=ids_taken(service, resumes=normalize_session_stem(path)),
    )
    session = Session(**resumed)
    if from_worker:
        resumed_on(service, session.session_id, HOST_NODE, known)
    await hear_again(service)
    return session


@node_op("sessions.resume", job=True)
async def resume_on_node(
    service: Any, *, progress: Callable[..., None], **request: Any
) -> dict[str, Any]:
    """The part of :func:`resume_session` for the engine, as a job.

    A file is resumed once at a time; who comes second hears how far the first is
    and gets its session.
    """
    file = Path(request["path"])
    resumes = _resuming.setdefault(session_key(file), _FileResumes())
    with resumes.heard_by(progress), progress_sink(resumes.report):
        async with resumes.turn:
            running = running_here(service, file)
            if running is not None and running[0] in meta_for(service):
                return session_handle(as_engine(service), running[0]).to_dict()
            return await _resume(service, **request)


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
    from_worker: bool = False,
    ends: Mapping[str, int] | None = None,
    cut: Mapping[str, Any] | None = None,
    apart: Sequence[str] = (),
) -> dict[str, Any]:
    """Adopt a saved session; no id that it gives is one of ``apart``.

    ``ends`` counts the events it had until then. ``cut`` tells of the machine that
    may have been answering then.
    """
    engine = as_engine(service)
    file = Path(path)
    if cut:
        await asyncio.to_thread(leave_open_turns, file)
    classes, inputs = (
        await asyncio.to_thread(_read_runs, file) if restore_runs else ({}, {})
    )
    options: dict[str, Any] = {}
    if closed_members:
        options["closed_members"] = closed_members
    if from_worker:
        options["graph_id"] = normalize_session_stem(file)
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
    _drop_replay_history(engine, sid)

    # Lifecycle registries must contain resumed graphs so listing and lookup
    # treat them like newly started sessions.
    store = engine._session_stores.get(sid)
    if from_worker and store is not None:
        await store.run(take_from_worker, store.meta, ends)
        if cut:
            await store.run(note_unanswered, store, **cut)
    meta = await store.run(store.load_meta) if store is not None else {}
    kind = _resolve_session_kind(meta)
    meta_for(service)[sid] = {
        "kind": kind,
        "name": name_in_meta(meta, sid),
        "config_path": meta.get("config_path", ""),
        "pwd": meta.get("pwd", os.getcwd()),
        "created_at": _now_iso(),
        "has_root": kind == "terrarium" and _graph_has_recipe_root(engine, sid),
        "resumed_from": str(file),
    }
    # Before the row of the list, which is made of what this writes.
    _live.track(engine)
    if store is not None:
        stores_for(service)[sid] = store
        index_dir = Path(store.path).parent
        if index_dir.name == "mirror":
            index_dir = index_dir.parent
        await asyncio.to_thread(_index_hooks.attach, sid, store, index_dir)
    _summary.track(engine)
    if classes or inputs:
        await apply_run_classes(
            engine, sid, classes, nudge=False, inputs=inputs, send_inputs=False
        )

    logger.info(
        "Resumed session registered with studio",
        session_id=sid,
        kind=kind,
        path=path,
    )
    return session_handle(engine, sid).to_dict()


def _read_runs(path: Path) -> tuple[dict[str, str], dict[str, list[dict]]]:
    """Run classes and waiting inputs of a session file (requires blocking).

    Both are empty when it cannot be read.
    """
    try:
        return read_run_classes(path), read_waiting_inputs(path)
    except (
        Exception
    ) as exc:  # noqa: BLE001 - resume proceeds with every creature running
        logger.warning(
            "run records unreadable; resuming every creature",
            path=str(path),
            error=str(exc),
        )
        return {}, {}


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
