"""Ask the node that writes to this machine's session folder about running sessions.

A saved session is read from its file. A running one is asked of its node, whose
open store alone knows the latest. Nodes on other machines write elsewhere; of
their sessions this machine has mirrored files.
"""

import asyncio
import math
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple
from weakref import WeakKeyDictionary

from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.studio.node.sessions.open_store import SessionNotLiveError
from kohakuterrarium.terrarium.multi_node.own.directory import KnownGraph, OwnDirectory
from kohakuterrarium.terrarium.multi_node.own.held_up import unless_held_up
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import found_at, moment, reading, refused

logger = get_logger(__name__)

operations.load()

# How long a list waits for a node process whose sessions it knows, for one that reported
# a change of them, and otherwise.
KNOWN_SECONDS = 0.02
CHANGED_SECONDS = 0.5
NEW_SECONDS = 3.0


def files_node(service: Any) -> str | None:
    """The node that writes to this machine's session folder, if there is one."""
    return getattr(service, "files_node", None)


async def ask_live(service: Any, operation: str, name: str, **args: Any) -> Any:
    """Run a ``sessions.*`` operation on the running session ``name``.

    Raises :class:`SessionNotLiveError` when it is not running here; its file is
    then complete.
    """
    node = files_node(service)
    if node is None:
        raise SessionNotLiveError(f"Session is not running: {name}")
    return await service.node_call(operation, {"name": name, **args}, node=node)


async def read_live(service: Any, operation: str, name: str, **args: Any) -> Any:
    """:func:`ask_live` for what changes nothing.

    While the node process is held up it raises :class:`SessionNotLiveError` too, also
    for a session that runs: its file has all but the last moment.
    """
    ask = partial(ask_live, service, operation, name, **args)
    directory = directory_of(service)
    if directory is None:
        return await ask()

    async def from_file() -> None:
        raise SessionNotLiveError(f"Session does not answer: {name}")

    return await unless_held_up(directory, ask, from_file)


def running_file(service: Any, name: str) -> Path | None:
    """The file of the session ``name`` that the node process here runs, by its report."""
    directory = directory_of(service)
    if directory is None:
        return None
    if (path := directory.path(name)) is not None:
        return path
    paths = map(directory.path, directory.graphs)
    return next((p for p in paths if p and normalize_session_stem(p) == name), None)


class Elsewhere(NamedTuple):
    """A session that another machine writes, whose copy is here."""

    node: str
    graph_id: str
    connected: bool

    async def ask(self, service: Any, operation: str, **args: Any) -> Any:
        """Run a ``sessions.*`` operation on it, at its machine."""
        asked = {"name": self.graph_id, **args}
        return await service.node_call(operation, asked, node=self.node)


def written_elsewhere(service: Any, path: Path) -> Elsewhere | None:
    """The running session of another machine that the file at ``path`` is a copy of."""
    mirror = getattr(service, "mirror", None)
    if mirror is None:
        return None
    here, own = path.resolve(), files_node(service)
    places = list(record_of(service).away.values())
    away = {graph: node for node, graph in places}
    homes = graph_homes(service)
    for graph_id, node in {**away, **homes}.items():
        if node != own and mirror.path_of(graph_id).resolve() == here:
            return Elsewhere(node, graph_id, graph_id in homes)
    return None


@dataclass
class _LastFacts:
    """What a node process said last of its sessions, and the question under way."""

    facts: dict[str, dict[str, Any]] = field(default_factory=dict)
    # When the question was asked that ``facts`` answer, and when the last one was.
    as_of: float = -math.inf
    # When a file that was refused for them is worth to be asked for again.
    again_at: float = math.inf
    asked_at: float = -math.inf
    asking: asyncio.Task | None = None
    # What it had reported of each session when that question was asked, and the
    # reports that a list has waited for.
    asked_with: dict[str, KnownGraph] = field(default_factory=dict)
    waited_for: dict[str, KnownGraph] = field(default_factory=dict)

    def ask(self, service: Any, node: str, reported: dict[str, KnownGraph]) -> None:
        self.asked_with, self.asked_at = reported, moment()
        self.asking = asyncio.create_task(_ask_for_facts(service, node, self))

    async def wait_until(self, when: float) -> None:
        """Wait for the answer to the question under way, up to the moment ``when``."""
        await asyncio.wait({self.asking}, timeout=max(0.0, when - moment()))

    def told(self, directory: OwnDirectory) -> dict[str, dict[str, Any]]:
        """The last answer, with what the node reported since of others."""
        found_at(self.as_of, again_at=self.again_at)
        return _with_reported(self.facts, directory)


def _same(some: dict[str, KnownGraph], others: dict[str, KnownGraph]) -> bool:
    return some.keys() == others.keys() and all(
        others[one] is graph for one, graph in some.items()
    )


_last_facts: WeakKeyDictionary[Any, _LastFacts] = WeakKeyDictionary()


async def live_facts(service: Any) -> dict[str, dict[str, Any]]:
    """``sessions.live_facts`` of that node; nothing when there is none.

    A node process that is held up or stopped holds up no list: then it is what it said
    last, which :func:`found_at` tells. It gets a little longer once for each change it
    reports.
    """
    node = files_node(service)
    if node is None:
        return {}
    directory = directory_of(service)
    if directory is None:
        return await service.node_call("sessions.live_facts", node=node)
    last = _last_facts.setdefault(service, _LastFacts())
    reported = dict(directory.graphs)
    known = reported.keys() <= last.facts.keys()
    changed = not _same(last.waited_for, reported)
    if last.asking is None or last.asking.done():
        last.ask(service, node, reported)
    elif directory.is_held_up or (known and not changed):
        # Lists that are read together wait for one answer, those after them no more.
        await last.wait_until(last.asked_at + KNOWN_SECONDS)
        return last.told(directory)
    if directory.is_held_up:
        patience = KNOWN_SECONDS
    elif not known:
        patience = NEW_SECONDS
    else:
        patience = CHANGED_SECONDS if changed else KNOWN_SECONDS
    until = moment() + patience
    await last.wait_until(until)
    if changed:
        if last.asking.done() and not _same(last.asked_with, reported):
            # That question was asked before the change.
            last.ask(service, node, reported)
        await last.wait_until(until)
        last.waited_for = reported
    return last.told(directory)


def _with_reported(
    facts: dict[str, dict[str, Any]], directory: OwnDirectory
) -> dict[str, dict[str, Any]]:
    missing = directory.graphs.keys() - facts.keys()
    return {**facts, **{one: _reported(directory, one) for one in missing}}


def _reported(directory: OwnDirectory, graph_id: str) -> dict[str, Any]:
    """What the node process reported of a session it did not answer about yet."""
    facts = directory.facts(graph_id) or {}
    path = facts.get("path")
    return {"path": path, "meta": facts.get("meta") or {}, "comes_back": path is None}


async def _ask_for_facts(service: Any, node: str, last: _LastFacts) -> None:
    asked_at = last.asked_at
    try:
        with reading() as this:
            last.facts = await service.node_call("sessions.live_facts", node=node)
            for fact in last.facts.values():
                if fact.get("unread"):
                    refused(fact["path"])
        last.as_of, last.again_at = min(asked_at, this.as_of), this.again_at
    except Exception as exc:
        logger.debug("the node did not say what its sessions are", error=str(exc))


__all__ = [
    "Elsewhere",
    "SessionNotLiveError",
    "ask_live",
    "files_node",
    "live_facts",
    "read_live",
    "running_file",
    "written_elsewhere",
]
