"""The host's side of managers: it sees the sessions of all machines and reaches them."""

import asyncio
from collections.abc import Awaitable, Callable, Collection, Mapping
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import too_old
from kohakuterrarium.laboratory.bundle import DeployError
from kohakuterrarium.laboratory.delivery.held import Delivery
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.machines.holder import HOST_NODE, TEAM_KEY, is_of_worker
from kohakuterrarium.session.machines.parts import is_part
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.opening import once_open
from kohakuterrarium.session.mirror.writer import SESSION_ENDED
from kohakuterrarium.studio.manage.afar.brought import brought_to
from kohakuterrarium.studio.node.sessions.here import (
    ask_here,
    is_session_here,
    paths_here,
)
from kohakuterrarium.studio.persistence.ended import end_saved
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_end
from kohakuterrarium.studio.persistence.resume.running import ask_workers, where_running
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.studio.sessions import lifecycle, topology
from kohakuterrarium.studio.sessions.owner import record_owner
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.rejoined import follow_sessions
from kohakuterrarium.studio.sessions.undone_start import undone_on_failure
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.group.changes import lost
from kohakuterrarium.terrarium.multi_node.record import is_being_resumed, record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.multi_node.sending import Message, sends
from kohakuterrarium.terrarium.multi_node.soon import ask_soon
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.remote import RemoteEngineError
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.logging import get_logger

changes = deferred_module("kohakuterrarium.studio.manage.change.actions")

logger = get_logger(__name__)

READ_SECONDS = 15.0
ANSWER_SECONDS = 30.0
TELL_SECONDS = 10.0

_BEGINS = "processing_start"
_TOLD = frozenset({"processing_end", "processing_error", "widget", SESSION_ENDED})

# Resumes the saved session of a file: on the machine that is named, or with its team;
# in the folder of that name, if there is one.
OpenSaved = Callable[[Any, Path, str | None, str], Awaitable[None]]
# Installs on a machine the packages that a creature, or with True a team, lacks there.
Bring = Callable[[Any, str, str, bool], Awaitable[list[str]]]


@sends("kt_send")
async def _write(worker: Any, message: Message) -> Any:
    body = {k: v for k, v in message.body.items() if k != "session_id"}
    try:
        return await worker.node_call("manage.write", body)
    except NodeOperationError as exc:
        raise InvalidRequestError(too_old(message.node)) from exc


class ManagedAfar:
    """Does for the managers of this computer what reaches other machines."""

    def __init__(self, service: Any, open_saved: OpenSaved, bring: Bring) -> None:
        self._service = service
        self._open_saved = open_saved
        self._bring = bring
        self._telling: set[asyncio.Task] = set()

    async def answer(self, what: str, args: Mapping[str, Any]) -> Any:
        """Carry out one request of a manager, with the rights of its account."""
        run = _ANSWERS.get(what)
        if run is None:
            raise InvalidRequestError(f"unknown request {what!r}")
        with typing_as(await self._service.group.spawns.account_rights()):
            return await run(self, **args)

    # What there is

    def _elsewhere(self) -> dict[str, str]:
        """Every graph that runs, or ran last, on a worker, with that one."""
        homes = graph_homes(self._service)
        found = {graph: node for graph, node in homes.items() if node != HOST_NODE}
        for worker in record_of(self._service).absent_workers():
            for graph in worker["sessions"]:
                if graph not in worker["stopping"]:
                    found.setdefault(graph, worker["node_id"])
        return found

    def _path_of(self, graph_id: str) -> str:
        return lasting_path(self._service.mirror.path_of(graph_id))

    def _asked_for(self, only: Collection[str], team: Collection[str]) -> bool:
        if not only:
            return True
        here = paths_here(self._service)
        known = {*team, *(self._path_of(graph) for graph in team)}
        known |= {lasting_path(here[graph]) for graph in team if graph in here}
        for one in only:
            stem = normalize_session_stem(Path(one))
            later = lifecycle.successor_of(self._service, stem)
            if one in known or lasting_path(one) in known or later in team:
                return True
        return False

    async def machines(self) -> list[str]:
        """The other machines that can take a session of this account now."""
        return await self._service.group.spawns.machines()

    async def sessions(
        self, *, only: list[str], exchanges: int, limit: int
    ) -> list[dict[str, Any]]:
        """The sessions with a part on a worker; of those parts all that is known."""
        service = self._service
        await follow_sessions(service)
        places, record = self._elsewhere(), record_of(service)
        teams = {frozenset(record.team_of(service, graph)) for graph in places}
        teams = {team for team in teams if self._asked_for(only, team)}
        wanted: dict[str, list[str]] = {}
        for graph in {graph for team in teams for graph in team if graph in places}:
            wanted.setdefault(places[graph], []).append(graph)
        parts = await self._read(wanted, exchanges, limit)
        names = {one.session_id: one.name for one in lifecycle.list_sessions(service)}
        return [self._team(team, places, parts, names) for team in teams]

    async def changed(
        self, *, folders: Mapping[str, list[str]], since: float
    ) -> dict[str, list[dict[str, Any]]]:
        """What changed in folders of the workers; one that does not tell is left out."""
        connected = self._service.connected_nodes()
        answers = await ask_each(
            (node, self._there(node, "manage.changed", folders=there, since=since))
            for node, there in folders.items()
            if node in connected
        )
        silent = {n: str(a) for n, a in answers if isinstance(a, BaseException)}
        if silent:
            logger.warning("folders not read", machines=silent)
        return {node: rows for node, rows in answers if node not in silent}

    async def coming(self, *, path: str) -> bool:
        """Whether a session comes back by itself, now or at a later try."""
        service, record = self._service, record_of(self._service)
        due = {
            graph
            for node in service.connected_nodes()
            for graph in record.returning(service, node)
        }
        due |= {
            graph
            for (_node, graph), why in record.returns.failed.items()
            if why.again_at is not None
        }
        due |= {g for _n, g in record.returns.cut_off if is_being_resumed(service, g)}
        return any(self._asked_for([path], {graph}) for graph in due)

    async def _read(
        self, wanted: Mapping[str, list[str]], exchanges: int, limit: int
    ) -> dict[str, dict[str, Any]]:
        """What the workers say of these graphs, with what is known of the others."""
        connected = self._service.connected_nodes()
        how = {"exchanges": exchanges, "limit": limit}
        answers = await ask_soon(
            self._service,
            [
                (
                    node,
                    ("manage.graphs", *sorted(graphs), exchanges, limit),
                    partial(
                        self._there, node, "manage.graphs", graph_ids=graphs, **how
                    ),
                )
                for node, graphs in wanted.items()
                if node in connected
            ],
        )
        found: dict[str, dict[str, Any]] = {}
        silent = {node: graphs for node, graphs in wanted.items()}
        for node, answer in answers:
            if isinstance(answer, BaseException):
                logger.warning("sessions not read", machine=node, error=str(answer))
                continue
            del silent[node]
            for graph, row in answer.items():
                found[graph] = {**row, "machine": node, "away": False}
        for node, graphs in silent.items():
            away = node not in connected
            for graph in graphs:
                found[graph] = self._known(node, graph) | {"away": away}
        for graph, part in found.items():
            part["path"] = self._path_of(graph)
        waiting = self._service.messages.has_waiting
        for part in found.values():
            for row in part["members"]:
                row["waits"] = waiting(row["id"])
        return found

    def _known(self, node: str, graph_id: str) -> dict[str, Any]:
        """A graph as its machine told it last."""
        rows, channels = [], set()
        for one in record_of(self._service).creatures.get(node, ()):
            if one.graph_id != graph_id:
                continue
            channels |= {*one.listen_channels, *one.send_channels}
            asks = (one.turn or {}).get("ask")
            rows.append(
                {
                    "id": one.creature_id,
                    "name": one.name,
                    "graph_id": graph_id,
                    "aliases": sorted({one.config_name, *one.former_names} - {""}),
                    "former_ids": list(one.former_ids),
                    "privileged": one.is_privileged,
                    "guest": one.guest is not None,
                    "running": one.is_running,
                    "turn": one.turn or {},
                    "question": asks
                    and {
                        "id": asks["id"],
                        "text": asks.get("text") or "",
                        "tool": asks.get("tool") or "",
                        "detail": "",
                        "choices": [],
                    },
                    "exchanges": [],
                }
            )
        return {
            "machine": node,
            "channels": sorted(channels),
            "started_by": {},
            "members": rows,
        }

    def _team(
        self,
        team: Collection[str],
        places: Mapping[str, str],
        parts: Mapping[str, dict[str, Any]],
        names: Mapping[str, str],
    ) -> dict[str, Any]:
        service = self._service
        there = sorted(graph for graph in team if graph in parts)
        here = [graph for graph in sorted(team) if is_session_here(service, graph)]
        first = min(team)
        meta = meta_for(service)
        titles = (
            *(names.get(graph) for graph in sorted(team)),
            *((meta.get(graph) or {}).get("name") for graph in sorted(team)),
            *(record_of(service).saved_title(graph) for graph in there),
            *(row["name"] for graph in there for row in parts[graph]["members"]),
        )
        own = there[0] if there else first
        folders = (
            *((parts[graph].get("folder"), places[graph]) for graph in there),
            *(
                (about.get("pwd"), normalize_node(about.get("on_node")))
                for about in (meta.get(graph) or {} for graph in sorted(team))
            ),
        )
        folder, folder_on = next((one for one in folders if one[0]), ("", ""))
        return {
            "id": first,
            "word": normalize_session_stem(Path(self._path_of(own))),
            "title": next(filter(None, titles), first),
            "path": self._path_of(own),
            "folder": folder,
            "folder_on": folder_on,
            "graphs": sorted(team),
            "words": [
                normalize_session_stem(Path(self._path_of(one))) for one in there
            ],
            "here": here,
            "parts": [parts[graph] for graph in there],
        }

    # What is done there

    async def _there(
        self, node: str, operation: str, seconds: float = READ_SECONDS, /, **args: Any
    ) -> Any:
        """Run an operation on a worker; what goes wrong is told in words."""
        if node not in self._service.connected_nodes():
            raise ConflictError(f"{node} is away now, so this cannot be done there")
        call = self._service.node_call(operation, args, node=node, timeout=seconds)
        try:
            return await while_heard(self._service.host, node, call)
        except (NodeOperationError, ServiceNotAvailableError) as exc:
            raise InvalidRequestError(too_old(node)) from exc
        except (NodeLostError, RequestAbortedError, RequestTimeoutError) as exc:
            raise ConflictError(lost(node)) from exc

    async def _must_take(self, machine: str) -> None:
        """Raise unless ``machine`` can take a session of this account now."""
        open_to_it = await self.machines()
        if machine in open_to_it:
            return
        away = {one["node_id"] for one in record_of(self._service).absent_workers()}
        what = "is away now" if machine in away else "is no machine that can take it"
        there = ", ".join(open_to_it) or "none"
        raise ConflictError(f"{machine} {what}. Others that can take it: {there}")

    async def start(
        self,
        *,
        machine: str,
        config: str,
        is_team: bool,
        folder: str,
        model: str,
        title: str,
        owner: str,
        mark: dict[str, Any],
        may_install: bool,
    ) -> dict[str, Any]:
        """Start a session on a worker, in which nothing waits for an approval.

        ``folder`` is one of that machine. ``mark`` says which manager started it. With
        ``may_install`` the packages it lacks there are brought. Returns the ``session``
        and what was ``installed``.
        """
        service = self._service
        await self._must_take(machine)
        rights = await service.group.spawns.account_rights()
        if folder:
            look = {"root": folder, "depth": 1, "private_closed": False}
            await self._there(machine, "files.tree", **look)
        elif rights.folders is not None:
            folder = rights.on(machine).open_here.named[0]
        how = {
            "on_node": machine,
            "pwd": folder or None,
            "llm": model or None,
            "name": title,
        }
        installed = []
        try:
            if may_install:
                installed = await self._bring(service, machine, config, is_team)
            if is_team:
                session = await lifecycle.start_terrarium(
                    service, config_path=config, **how
                )
            else:
                place = await brought_to(service, machine, config)
                session = await lifecycle.start_creature(
                    service, config_path=place.config, sent=place.folder, **how
                )
        except (DeployError, InvalidRequestError, KeyError, RemoteEngineError) as exc:
            why = exc.message if isinstance(exc, RemoteEngineError) else exc.args[0]
            raise InvalidRequestError(f"{machine} did not start it: {why}") from exc
        started = session.session_id
        async with undone_on_failure(lambda: lifecycle.stop_session(service, started)):
            marked = {"graph_id": started, "mark": mark}
            await self._there(machine, "manage.ungate", ANSWER_SECONDS, **marked)
        await record_owner(service, session, owner)
        return {"session": started, "installed": installed}

    async def write(
        self,
        *,
        machine: str,
        session_id: str,
        creature_id: str,
        text: str,
        sender: str,
        kind: str,
    ) -> dict[str, Any]:
        """Write to a creature of a worker; for one that is away the message waits."""
        body = {
            "session_id": session_id,
            "creature_id": creature_id,
            "text": text,
            "sender": sender,
            "kind": kind,
            "message_id": generate_message_id(),
        }
        rights = await self._service.group.spawns.account_rights()
        message = Message("kt_send", creature_id, body, machine, rights)
        if await self._service.messages.put(message) is Delivery.HELD:
            return {"held_for": self._service.messages.home_of(message)}
        if message.failure is not None:
            raise message.failure
        return message.answer

    async def reply(self, *, machine: str, **args: Any) -> None:
        """Answer what a creature of a worker waits with."""
        await self._there(machine, "manage.answer", ANSWER_SECONDS, **args)

    async def say(
        self,
        *,
        session_id: str,
        channel: str,
        text: str,
        sender: str,
        sender_id: str,
        reply_to: str | None,
    ) -> dict[str, Any]:
        """Send to a channel; ``held_for`` names the machines that get it later."""
        sent = await topology.send_to_channel(
            self._service,
            session_id,
            channel,
            text,
            sender=sender,
            sender_id=sender_id,
            reply_to=reply_to,
        )
        return {"message_id": sent.message_id, "held_for": list(sent.held_for)}

    async def channel(
        self, *, session_id: str, channel: str, last: int
    ) -> list[dict[str, Any]]:
        """What was said in a channel, on all its machines that are there."""
        return await self._service.channel_history(
            session_id, channel, limit=last, recorded=True
        )

    async def change(
        self, *, action: str, subject: dict[str, Any], args: dict[str, Any]
    ) -> str:
        """Do to a session with a part on a worker what a manager does to one here."""
        asked = changes.Subject(**subject)
        return await changes.ACTIONS[action](self._service, asked, args)

    async def ungate(self, *, path: str, mark: dict[str, Any]) -> None:
        """Have no part of a session on a worker wait for an approval."""
        places = self._elsewhere()
        for graph, node in places.items():
            team = record_of(self._service).team_of(self._service, graph)
            if self._asked_for([path], team):
                await self._there(node, "manage.ungate", graph_id=graph, mark=mark)

    async def end_saved(self, *, path: str) -> None:
        """End a session that does not run, with its team."""
        file = Path(path)
        find = partial(resolve_session_path, session_dir=file.parent, partial=False)
        async with one_end(file, how="ended"):
            names = await asyncio.to_thread(end_saved, file, find)
        settled = {normalize_session_stem(file), *names}
        record_of(self._service).returns.settle_graphs(settled)

    async def resume(self, *, path: str, on: str = "", folder: str = "") -> None:
        """Resume a saved session on its machine, or on the machine ``on``.

        One that runs already stays as it is, but where ``on`` is another machine:
        then it stops first, and runs again where it was if it does not start there.
        """
        file, service = Path(path), self._service
        name = normalize_session_stem(file)
        if on:
            await self._bring_to(on, file, folder)
            return
        keys = ("on_node", TEAM_KEY)
        meta = await once_open(
            lambda: asyncio.to_thread(read_session_meta, file, keys=keys)
        )
        owner = meta["on_node"] if is_of_worker(meta) else HOST_NODE
        if owner != HOST_NODE and owner not in service.connected_nodes():
            raise ConflictError(
                f"{name} is on {owner}, which is away now, so nothing was sent. Try "
                f"again once {owner} is back. The user can also open it from the "
                "history and choose to go on with it on this computer"
            )
        await self._open_saved(service, file, None if meta.get(TEAM_KEY) else owner, "")

    async def _bring_to(self, machine: str, file: Path, folder: str) -> None:
        """Have a session run on ``machine``, wherever it runs now."""
        service = self._service
        if machine != HOST_NODE:
            await self._must_take(machine)
        await ask_workers(service, [file])
        running = await where_running(service, file)
        if running is not None:
            if running[1] == machine:
                return
            await lifecycle.stop_session(service, running[0])
        try:
            await self._open_saved(service, file, machine, folder)
        except Exception:
            if running is not None:
                await self._open_saved(service, file, running[1], "")
            raise

    # What is told to the managers

    def happened(self, session_id: str, event_type: str) -> None:
        """A worker recorded an event of this type in a session."""
        if is_part(session_id):
            return
        if event_type == _BEGINS or event_type in _TOLD:
            team = record_of(self._service).team_of(self._service, session_id)
            self._tell(team, began=event_type == _BEGINS)

    def is_back(self, node: str) -> None:
        """A worker joined, and the host knows again what it runs."""
        self._tell(None, began=False)

    def _tell(self, graphs: Collection[str] | None, *, began: bool) -> None:
        """Tell the managers of these graphs, or that anything may be different now."""
        if not self._has_managers():
            return
        paths = None
        if graphs is not None:
            here = paths_here(self._service)
            known = {str(here[graph]) for graph in graphs if graph in here}
            paths = sorted(known | {self._path_of(graph) for graph in graphs})
        telling = asyncio.create_task(
            self._own("manage.heard", paths=paths, began=began)
        )
        self._telling.add(telling)
        telling.add_done_callback(self._telling.discard)

    def _has_managers(self) -> bool:
        """Whether the process that managers live in runs; one is not started for this."""
        return self._service.local is not None or self._service.host.has_own_node

    async def _own(self, operation: str, **args: Any) -> Any:
        try:
            return await asyncio.wait_for(
                ask_here(self._service, operation, **args), TELL_SECONDS
            )
        except Exception as exc:  # noqa: BLE001 - it looks by itself after a restart
            logger.warning(
                "managers were not told", operation=operation, error=str(exc)
            )
            return None

    async def letter(
        self, graph_id: str, sender: str, name: str, message: Any, message_id: str
    ) -> bool:
        """Bring what a creature of a worker wrote to a manager; whether there is one."""
        if not self._has_managers():
            return False
        service = self._service
        team = sorted(record_of(service).team_of(service, graph_id))
        titles = {one.session_id: one.name for one in lifecycle.list_sessions(service)}
        here = paths_here(service)
        path = next((str(here[graph]) for graph in team if graph in here), "")
        path = lasting_path(path) if path else self._path_of(graph_id)
        entry = {
            "session": normalize_session_stem(Path(path)),
            "title": next((titles[graph] for graph in team if graph in titles), ""),
            "path": path,
            "creature": sender,
            "text": str(message),
        }
        how = {"name": name, "entry": entry, "message_id": message_id}
        return bool(await self._own("manage.letter", **how))


_ANSWERS: dict[str, Callable[..., Awaitable[Any]]] = {
    "answer": ManagedAfar.reply,
    "change": ManagedAfar.change,
    "changed": ManagedAfar.changed,
    "channel": ManagedAfar.channel,
    "coming": ManagedAfar.coming,
    "end_saved": ManagedAfar.end_saved,
    "machines": ManagedAfar.machines,
    "resume": ManagedAfar.resume,
    "say": ManagedAfar.say,
    "sessions": ManagedAfar.sessions,
    "start": ManagedAfar.start,
    "ungate": ManagedAfar.ungate,
    "write": ManagedAfar.write,
}

__all__ = ["ManagedAfar"]
