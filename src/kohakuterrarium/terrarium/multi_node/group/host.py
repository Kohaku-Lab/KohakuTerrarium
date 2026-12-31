"""The host's side of the group tools: it alone sees a graph on several machines."""

from collections.abc import Awaitable, Callable, Collection
from contextlib import nullcontext, suppress
from typing import TYPE_CHECKING, Any, Protocol

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestAbortedError,
    RequestEndedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import too_old
from kohakuterrarium.terrarium.graph.ownership import ancestors, descendants
from kohakuterrarium.terrarium.multi_node.asking import ask_each
from kohakuterrarium.terrarium.multi_node.group.changes import (
    ClusterChanges,
    absence,
    lost,
)
from kohakuterrarium.terrarium.multi_node.group.joined import ids_now, joined_context
from kohakuterrarium.terrarium.multi_node.group.kin import KinAcrossMachines
from kohakuterrarium.terrarium.multi_node.group.node import (
    ALLOW_MORE,
    DELIVER,
    DRIVES,
    MONEY,
)
from kohakuterrarium.terrarium.multi_node.group.parts import (
    gather_parts,
    is_there,
    part_of,
)
from kohakuterrarium.terrarium.multi_node.group.spawns import HostSpawns
from kohakuterrarium.terrarium.multi_node.names import is_here
from kohakuterrarium.terrarium.multi_node.record import (
    HOST_NODE,
    changing_teams,
)
from kohakuterrarium.terrarium.multi_node.routing import (
    Unheard,
    graph_homes,
    is_coming,
    is_starting,
    machines_missed,
    may_return,
    unheard_creature,
)
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.node.unanswered import (
    AWAY,
    kind_of,
    not_answered,
)
from kohakuterrarium.terrarium.tools.changes import ChangeRefused
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    GroupToolError,
    resolve_group_target,
)
from kohakuterrarium.terrarium.tools.lifecycle import (
    GroupControlNodeTool,
    GroupRemoveNodeTool,
)
from kohakuterrarium.terrarium.tools.permission import message_refusal
from kohakuterrarium.terrarium.tools.wire import GroupWireTool

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

DELIVER_SECONDS = 5.0
DRIVES_SECONDS = 15.0
ALLOW_SECONDS = 10.0

_TOOLS = {
    tool().tool_name: tool
    for tool in (
        GroupChannelTool,
        GroupControlNodeTool,
        GroupRemoveNodeTool,
        GroupWireTool,
    )
}


class UnknownAskerError(PermissionError):
    """A machine asks for a creature that does not run there."""


class ManagersProtocol(Protocol):
    """Those who manage the whole KT, seen from the other machines."""

    async def letter(
        self, graph_id: str, sender: str, name: str, message: Any, message_id: str
    ) -> bool:
        """Bring what a creature wrote to the manager ``name``; whether there is one."""

    def is_back(self, node: str) -> None:
        """A machine joined, and it is known again what runs there."""


class GroupHost:
    """Answers the machines for their creatures; ``machine`` is who really asks."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self.service = service
        self.kin = KinAcrossMachines(service)
        self.spawns = HostSpawns(self)
        #: Set by the server: enters the new session of a machine into its list.
        self.learn: Callable[[str], Awaitable[None]] = _not_listed
        #: Set by the server: stops a session of a machine, or ends its conversation.
        self.stop_session: Callable[[str, str, bool], Awaitable[None]] = _not_listed
        #: Set by the server.
        self.managers: ManagersProtocol | None = None

    def is_awaited(
        self, machine: str, *, peer: str, graph_id: str, channel: str, booked: bool
    ) -> bool:
        """Whether ``peer`` may come to hear a channel of a graph of ``machine``.

        Its session is away or being resumed, or with ``booked`` it is to hear it.
        """
        here = is_here(self.service, graph_id=graph_id)
        home = HOST_NODE if here else graph_homes(self.service).get(graph_id, machine)
        if home != machine:
            raise UnknownAskerError(f"{machine!r} does not run {graph_id!r}")
        record = self.service._record
        # A machine that is late with a new name asks by the one before.
        for note in record.renamed_channels.of([graph_id]):
            channel = note.new if note.old == channel else channel
        key = (peer, machine, graph_id, channel)
        if booked and (key in record.subscriptions or key in self.service._cross_subs):
            return True
        return may_return(self.service, graph_id)

    async def parts(self, machine: str, creature_id: str) -> list[dict[str, Any]]:
        """Every part of the graph a creature is in, its own one first.

        Each names its ``machine``. One that is away says since when and one that
        does not answer is ``silent``; both hold what is known from before.
        """
        service = self.service
        if service.home_of(creature_id) is None:
            await service.list_creatures(nodes={machine})
        if service.home_of(creature_id) != machine:
            raise UnknownAskerError(f"{machine!r} does not run {creature_id!r}")
        own = await part_of(service, machine, creature_id=creature_id)
        if own is None:
            raise UnknownAskerError(f"{creature_id!r} is in no graph")
        team = service._record.team_of(service, own["graph_id"])
        return [own, *await gather_parts(service, team - {own["graph_id"]})]

    async def send(
        self,
        machine: str,
        *,
        creature_id: str,
        to: str,
        message: Any,
        message_id: str,
    ) -> dict[str, Any]:
        """Bring a ``group_send`` message to a creature on another machine.

        ``to`` with an id: it arrived. ``away``: the machine it waits for.
        ``refused``: why it may not go. ``unknown``: the graph has no such creature;
        ``may_return`` says that it may get it back, ``missed`` which machines of the
        team are away, and ``coming`` that it may just be coming back: its session is
        about to be resumed, or one is and it is not known yet who belongs to the team.
        """
        try:
            parts, gctx = await self._joined(machine, creature_id)
        except RequestTimeoutError:
            return {"away": machine}
        try:
            target = resolve_group_target(gctx, to)
        except GroupToolError as exc:
            caller = gctx.caller
            if self.managers is not None and await self.managers.letter(
                caller.graph_id, caller.name, to, message, message_id
            ):
                return {"to": to}
            record = self.service._record
            team = record.team_of(self.service, caller.graph_id)
            back = may_return(self.service, caller.graph_id, to)
            back = back and to not in record.removed_creatures.names(team)
            coming = is_coming(self.service, caller.graph_id, to)
            return {
                "unknown": str(exc),
                "may_return": back,
                "coming": back and coming,
                "missed": machines_missed(self.service, caller.graph_id),
            }
        refusal = message_refusal(gctx, target)
        if refusal:
            return {"refused": refusal}
        there = next(p for p in parts if p["graph_id"] == target.graph_id)
        if absence(there) and target.status == "stopped":
            return {"refused": f"target {target.name!r} is not running"}
        if "away_since" in there:
            return {"away": target.machine}
        args = {
            "creature_id": target.creature_id,
            "sender": gctx.caller.name,
            "from_guest": gctx.caller.is_guest,
            "message": message,
            "message_id": message_id,
        }
        return await self.deliver(target.machine, target.creature_id, args)

    async def deliver(
        self, machine: str, creature_id: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        """Hand a message to a machine; answers as :meth:`send` does."""
        service = self.service
        if machine not in service._remotes:
            return {"away": machine}
        # Asked before, since a resume may end while the answer is on its way.
        starting = is_starting(service, creature_id)
        call = service.node_call(DELIVER, args, node=machine, timeout=DELIVER_SECONDS)
        try:
            refusal = await while_heard(service._host, machine, call)
        except NodeOperationError:
            return {"refused": too_old(machine)}
        except (NodeLostError, RequestAbortedError):
            return {"away": machine}
        except KeyError:
            # Its connection may have ended a moment before the service hears of it.
            if machine != service.node_id and not service._host.client_instance(
                machine
            ):
                return {"away": machine}
            return {"unknown": f"{creature_id!r} no longer runs on {machine!r}"}
        except RequestEndedError as exc:
            return {"refused": f"machine {machine!r} did not take the message: {exc}"}
        except RequestTimeoutError:
            return {"away": machine}
        if not refusal:
            return {"to": creature_id}
        starting = starting or is_starting(service, creature_id)
        if starting or await self._starts_there(machine, creature_id):
            return {"away": machine}
        return {"refused": refusal}

    async def _starts_there(self, machine: str, creature_id: str) -> bool:
        """Whether a creature that did not run a moment ago does now, or is started by its
        machine, which goes on with a resume when its connection ends."""
        try:
            part = await part_of(self.service, machine, creature_id=creature_id)
        except (NodeLostError, RequestAbortedError):
            return True
        except (NodeOperationError, RequestEndedError):
            return False
        except RequestTimeoutError:
            return True
        if part is None:
            return False
        own = (one for one in part["creatures"] if one["creature_id"] == creature_id)
        runs = any(one["status"] in ("busy", "idle") for one in own)
        return runs or bool(part.get("coming"))

    async def money(
        self, machine: str, *, creature_id: str, to: str, word: str, value: Any
    ) -> bool:
        """Bring a word on the money of a team up to a creator, or down from it.

        False while its machine is away; one that is not in the line of the asker, or
        whose KT does not know of it, is told nothing.
        """
        lines = {"held": ancestors, "gone": ancestors, "go_on": descendants}
        if word not in lines:
            return True
        there = await self._relative(machine, creature_id, to, lines[word])
        if there is None:
            return True
        if not is_there(there):
            return False
        body = {"to": to, "word": word, "value": value}
        node, service = there["machine"], self.service
        call = service.node_call(MONEY, body, node=node, timeout=DELIVER_SECONDS)
        try:
            await while_heard(service._host, node, call)
        except NodeOperationError:
            return True
        except (NodeLostError, RequestAbortedError, RequestTimeoutError):
            return False
        return True

    async def allow_more(self, machine: str, *, creature_id: str, to: str) -> bool:
        """Raise the limit of the creator ``to``, which holds a creature of ``machine``.

        False for one that is not above it. Raises what says why the machine of the
        creator did not do it.
        """
        there = await self._relative(machine, creature_id, to, ancestors)
        if there is None:
            return False
        node, service = there["machine"], self.service
        if "away_since" in there:
            raise not_answered(AWAY, node)
        body = {"to": to, "held": creature_id}
        call = service.node_call(ALLOW_MORE, body, node=node, timeout=ALLOW_SECONDS)
        try:
            return await while_heard(service._host, node, call)
        except (NodeOperationError, ServiceNotAvailableError) as exc:
            raise ConflictError(too_old(node)) from exc
        except (NodeLostError, RequestAbortedError, RequestTimeoutError) as exc:
            if not (kind := kind_of(exc)):
                raise
            raise not_answered(kind, node) from exc

    async def _relative(
        self,
        machine: str,
        creature_id: str,
        to: str,
        line: Callable[[Any, str], Collection[str]],
    ) -> dict[str, Any] | None:
        """The part of the graph with ``to``; None when it is not in ``line`` of the
        creature."""
        parts, gctx = await self._joined(machine, creature_id)
        now = ids_now(one for part in parts for one in part["creatures"])
        target = now.get(to)
        if target not in line(gctx.graph, creature_id):
            return None
        return next(
            part
            for part in parts
            if any(one["creature_id"] == target for one in part["creatures"])
        )

    async def act(
        self, machine: str, *, creature_id: str, tool: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        """Run a group tool on the whole graph, for a creature of ``machine``."""
        runs = _TOOLS[tool]()
        lock = nullcontext() if runs.only_reads(args) else changing_teams(self.service)
        async with lock:
            parts, gctx = await self._joined(machine, creature_id)
            gctx.changes = ClusterChanges(self, parts, gctx)
            result = await runs._run(gctx, args)
        return {"output": result.output, "error": result.error}

    async def remove(
        self, creature_id: str, *, subtree: bool = False
    ) -> list[dict[str, str]] | None:
        """Remove a creature for the user; None when its graph is on one machine.

        Its children and links on other machines follow. Returns the ``name`` and
        ``machine`` of each creature that goes when its machine is back.
        """
        service, home = self.service, self.service.home_of(creature_id)
        known = service.names.get(creature_id)
        graph_id = next((g for g, node, _id in known if node == home), "")
        absent = unheard_creature(service, creature_id, None)
        alone = len(service._record.team_of(service, graph_id)) < 2
        if absent is None and (not graph_id or alone):
            return None
        async with changing_teams(service):
            try:
                parts, gctx = (
                    await self._joined_absent(absent)
                    if absent is not None
                    else await self._joined(home, creature_id)
                )
            except (NodeOperationError, ServiceNotAvailableError):
                return None
            changes = ClusterChanges(self, parts, gctx)
            done = await changes.remove(creature_id, subtree=subtree, by_user=True)
        return done["waiting"]

    async def stop(self, creature_id: str) -> list[dict[str, str]] | None:
        """Stop a creature for the user once its machine is back; None when it is there.

        Returns its ``name`` and ``machine``.
        """
        absent = unheard_creature(self.service, creature_id, None)
        if absent is None:
            return None
        async with self.service._cluster_lock():
            parts, gctx = await self._joined_absent(absent)
            changes = ClusterChanges(self, parts, gctx)
            with suppress(ChangeRefused):  # noted before
                await changes.control(creature_id, "stop", by_user=True)
        member = gctx.caller
        return [{"name": member.name, "machine": member.machine}]

    async def start(self, creature_id: str) -> bool:
        """Take back that a creature is stopped once its machine is back.

        False when nothing is noted for it or its machine is there.
        """
        absent = unheard_creature(self.service, creature_id, None)
        if absent is None:
            return False
        async with self.service._cluster_lock():
            parts, gctx = await self._joined_absent(absent)
            changes = ClusterChanges(self, parts, gctx)
            try:
                await changes.control(creature_id, "start", by_user=True)
            except ChangeRefused:
                return False
        return True

    async def drives(
        self, machine: str, *, creature_id: str, tool: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        """Use a Drive tool on the other machines of a creature's graph.

        ``answers`` holds what each that has the Drive said, ``missing`` why others
        could not be asked.
        """
        parts, gctx = await self._joined(machine, creature_id)
        others = [part for part in parts if part["graph_id"] != gctx.caller.graph_id]
        assignee = str(args.get("assignee") or "").strip()
        if assignee and args.get("action") == "create":
            try:
                target = resolve_group_target(gctx, assignee)
            except GroupToolError as exc:
                return {"answers": [{"error": str(exc)}], "missing": []}
            others = [part for part in others if part["graph_id"] == target.graph_id]
        there = [part for part in others if is_there(part)]
        missing = [absence(part) for part in others if not is_there(part)]
        shared = {"tool": tool, "args": args, "caller_id": creature_id, "parts": parts}
        asked = await ask_each(
            (part["machine"], self._ask_drives(part, shared)) for part in there
        )
        answers = []
        for node, answer in asked:
            match answer:
                case NodeOperationError() | ServiceNotAvailableError():
                    missing.append(too_old(node))
                case NodeLostError() | RequestTimeoutError():
                    missing.append(lost(node))
                case BaseException():
                    answers.append({"error": f"on machine {node!r}: {answer}"})
                case dict():
                    answers.append(answer)
        return {"answers": answers, "missing": missing}

    async def _ask_drives(self, part: dict[str, Any], shared: dict[str, Any]) -> Any:
        node, service = part["machine"], self.service
        call = service.node_call(
            DRIVES,
            {**shared, "graph_id": part["graph_id"]},
            node=node,
            timeout=DRIVES_SECONDS,
        )
        return await while_heard(service._host, node, call)

    async def _joined(
        self, machine: str, creature_id: str
    ) -> tuple[list[dict[str, Any]], GroupContext]:
        """The whole graph of a creature, and its place in it."""
        parts = await self.parts(machine, creature_id)
        gctx = joined_context(parts, creature_id)
        if gctx is None:
            raise UnknownAskerError(f"{creature_id!r} is in no graph")
        return parts, gctx

    async def _joined_absent(
        self, absent: Unheard
    ) -> tuple[list[dict[str, Any]], GroupContext]:
        """As :meth:`_joined`, for a creature whose machine does not answer."""
        team = self.service._record.team_of(self.service, absent.graph_id)
        parts = await gather_parts(self.service, team)
        gctx = joined_context(parts, absent.creature_id)
        if gctx is None:
            raise UnknownAskerError(f"{absent.creature_id!r} is in no graph")
        return parts, gctx


async def _not_listed(*_asked: Any) -> None:
    """Stands in for a server that keeps no list of sessions."""


__all__ = ["GroupHost", "UnknownAskerError"]
