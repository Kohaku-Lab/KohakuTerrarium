"""What a service of several machines runs on this computer, and how to ask for it.

Its engine runs in this process or in the node process. What is read here is known at
once: from the engine, or from the last report of the node process.
"""

from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.readonly.target import active_resume_graph
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.node.sessions.handles import (
    has_session,
    is_coming,
    order_kept,
    session_creatures,
    session_handle,
    session_listings,
)
from kohakuterrarium.studio.sessions.handles import Session, SessionListing
from kohakuterrarium.terrarium.graph.topology import successor
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory, rested
from kohakuterrarium.terrarium.service.node.calls import hear_job
from kohakuterrarium.terrarium.service.node.jobs import job_result
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import operation
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.terrarium.session.own_order import Order, joined_order
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import reporter

logger = get_logger(__name__)

HOST_NODE = "_host"

# The operations import this module; a process offers them once they are loaded.
_load_operations = deferred("kohakuterrarium.studio.node.operations:load")


def directory_of(service: Any) -> OwnDirectory | None:
    """What the node process of ``service`` reported; None when it has none."""
    return getattr(service, "directory", None)


def runs_here(service: Any) -> bool:
    """Whether ``service`` runs creatures on this computer."""
    return directory_of(service) is not None or local_service(service) is not None


async def ask_here(service: Any, name: str, /, **args: Any) -> Any:
    """Run a node operation on this computer; ``KeyError`` without an engine here."""
    here = local_service(service)
    if here is not None:
        _load_operations()
        return await here.node_call(name, args)
    return await service.node_call(name, args, node=HOST_NODE)


async def ask_what_runs_here(service: Any) -> bool:
    """Have the newest report of the node process; False without one that runs.

    It reports by itself a moment after a change, and before each of its answers.
    """
    directory = directory_of(service)
    if directory is None or directory.asleep or not directory.is_current:
        return False
    try:
        await ask_here(service, "sessions.at_work")
    except Exception as exc:  # noqa: BLE001 - what is known stays
        logger.debug("the node process does not answer", error=str(exc))
        return False
    return True


async def stream_here(service: Any, name: str, /, **args: Any) -> NodeStream:
    """Open a node stream on this computer; ``KeyError`` without an engine here."""
    here = local_service(service)
    if here is not None:
        _load_operations()
        return await here.node_stream(name, args)
    return await service.node_stream(name, args, node=HOST_NODE)


async def job_here(service: Any, name: str, /, **args: Any) -> Any:
    """Run a long node operation on this computer and pass its progress on."""
    here = local_service(service)
    if here is not None:
        _load_operations()
        return await operation(name).run(here, progress=reporter(), **args)
    state = await service.start_job(name, args, node=HOST_NODE)
    try:
        state = await hear_job(service, state)
    except NotFoundError as exc:
        # A process that started again does not know the job.
        raise NodeLostError(
            "The node stopped while it worked on this", node=HOST_NODE
        ) from exc
    return job_result(state)


def _facts(service: Any, session_id: str) -> Mapping[str, Any] | None:
    directory = directory_of(service)
    return None if directory is None else directory.facts(session_id)


def is_session_here(service: Any, session_id: str) -> bool:
    """Whether a session runs on this computer."""
    if (directory := directory_of(service)) is not None:
        return session_id in directory.graphs
    here = local_service(service)
    return here is not None and has_session(here.engine, session_id)


def is_coming_here(service: Any, session_id: str) -> bool:
    """Whether a session on this computer is still being resumed."""
    if directory_of(service) is not None:
        facts = _facts(service, session_id)
        return facts is not None and bool(facts.get("coming"))
    here = local_service(service)
    return here is not None and is_coming(here.engine, session_id)


def session_here(service: Any, session_id: str) -> Session:
    """A session that runs on this computer; ``KeyError`` when it does not."""
    directory = directory_of(service)
    if directory is None:
        here = local_service(service)
        if here is None:
            raise KeyError(f"session {session_id!r} not found")
        return session_handle(here.engine, session_id)
    if (graph := directory.graphs.get(session_id)) is None:
        raise KeyError(f"session {session_id!r} not found")
    session = Session(**graph.session())
    if not directory.is_current:
        for status in session.creatures:
            status |= {"turn": rested(status.get("turn")), "is_processing": False}
    return session


def order_here(service: Any, session_id: str) -> Order:
    """The order the user gave the lists of a session on this computer."""
    if directory_of(service) is not None:
        return joined_order([(_facts(service, session_id) or {}).get("order")])
    return order_kept(local_service(service).engine, session_id)


def listings_here(service: Any) -> tuple[list[SessionListing], set[str]]:
    """One listing per session on this computer, and which are still being resumed.

    Both are of one moment: a listing without its creatures is never told as whole.
    """
    if (directory := directory_of(service)) is not None:
        told = [graph.facts for graph in list(directory.graphs.values())]
        listings = [SessionListing(**facts["listing"]) for facts in told]
        coming = [bool(facts.get("coming")) for facts in told]
        return listings, {
            one.session_id for one, comes in zip(listings, coming) if comes
        }
    here = local_service(service)
    if here is None:
        return [], set()
    engine = here.engine
    # Another thread goes on with the resume meanwhile.
    ids = [graph.graph_id for graph in engine.list_graphs()]
    before = {sid for sid in ids if is_coming(engine, sid)}
    listings = session_listings(engine)
    after = {one.session_id for one in listings if is_coming(engine, one.session_id)}
    return listings, before | after


def sessions_here(service: Any, session_ids: Collection[str]) -> list[str]:
    """Those of ``session_ids`` that run on this computer."""
    return [sid for sid in session_ids if is_session_here(service, sid)]


def creatures_here(service: Any, session_ids: Collection[str]) -> list[dict[str, Any]]:
    """The status of the creatures of those sessions that run on this computer."""
    found: list[dict[str, Any]] = []
    for sid in sessions_here(service, session_ids):
        if directory_of(service) is not None:
            found += session_here(service, sid).creatures
        else:
            here = local_service(service)
            found += session_creatures(here.engine, sid, node_id=here.node_id)
    return found


def session_of_creature(service: Any, creature_id: str) -> str | None:
    """The session of a creature on this computer; None when it does not run here."""
    if (directory := directory_of(service)) is not None:
        info = directory.creature(creature_id)
        return None if info is None else info.graph_id
    here = local_service(service)
    if here is None or creature_id not in here.engine:
        return None
    return here.engine.get_creature(creature_id).graph_id


def successor_here(service: Any, session_id: str) -> str | None:
    """The session on this computer that one which a merge ended is part of now."""
    if (directory := directory_of(service)) is not None:
        return successor(directory.went_on, session_id)
    here = local_service(service)
    return None if here is None else here.engine.successor_of(session_id)


def is_creature_here(service: Any, creature_id: str) -> bool:
    """Whether this computer runs a creature."""
    return session_of_creature(service, creature_id) is not None


def running_here(service: Any, path: Path) -> tuple[str, str] | None:
    """The session id and the node of the saved session ``path``, if it runs here."""
    if directory_of(service) is not None:
        for session_id, own in paths_here(service).items():
            if own.resolve() == path.resolve():
                return session_id, HOST_NODE
        return None
    here = local_service(service)
    graph_id = active_resume_graph(here.engine, path) if here is not None else None
    return None if graph_id is None else (graph_id, here.node_id)


def paths_here(service: Any) -> dict[str, Path]:
    """The file of each session that runs on this computer and is saved."""
    if (directory := directory_of(service)) is not None:
        return {
            session_id: Path(graph.facts["path"])
            for session_id, graph in directory.graphs.items()
            if graph.facts["path"]
        }
    return {sid: Path(store.path) for sid, store in stores_here(service).items()}


def kept_paths_here(service: Any) -> dict[str, str]:
    """The ``kept_path`` of each of :func:`paths_here`."""
    if (directory := directory_of(service)) is not None:
        return {
            session_id: graph.facts["kept_path"]
            for session_id, graph in directory.graphs.items()
            if graph.facts["path"]
        }
    return {sid: store.kept_path for sid, store in stores_here(service).items()}


def stores_here(service: Any) -> dict[str, SessionStore]:
    """The files that this process has open for sessions, by session."""
    here = local_service(service)
    return {} if here is None else dict(here.engine._session_stores)


__all__ = [
    "ask_here",
    "ask_what_runs_here",
    "creatures_here",
    "directory_of",
    "is_coming_here",
    "is_creature_here",
    "is_session_here",
    "job_here",
    "listings_here",
    "paths_here",
    "running_here",
    "runs_here",
    "session_here",
    "session_of_creature",
    "successor_here",
    "sessions_here",
    "stores_here",
    "stream_here",
]
