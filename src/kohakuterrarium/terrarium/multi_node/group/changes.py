"""What the group tools do to a graph on several machines, carried out by each."""

from collections.abc import Iterable, Mapping
from contextlib import suppress
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.errors import KTError
from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import (
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import too_old
from kohakuterrarium.terrarium.graph.ownership import children_of, descendants
from kohakuterrarium.terrarium.multi_node.away.removed_creatures import RemovedCreature
from kohakuterrarium.terrarium.multi_node.away.stopped_sessions import keep_running
from kohakuterrarium.terrarium.multi_node.channels.edits import note_deleted
from kohakuterrarium.terrarium.multi_node.channels.earlier import send_earlier
from kohakuterrarium.terrarium.multi_node.group.node import CHANGE
from kohakuterrarium.terrarium.multi_node.group.settle import Settled, as_known, settle
from kohakuterrarium.terrarium.multi_node.record import part_removed
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.multi_node.soon import list_now
from kohakuterrarium.terrarium.multi_node.team_name import one_name
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.tools.changes import (
    HOLDS,
    SESSION_STOPS,
    TAKES_BACK,
    ChangeRefused,
    pick_messages,
)
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.status_text import away_since

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.group.host import GroupHost

CHANGE_SECONDS = 30.0


class MachineLostError(KTError):
    """A machine stopped answering in the middle of a change."""


class ClusterChanges:
    """:class:`~kohakuterrarium.terrarium.tools.changes.LocalChanges` for a joined graph."""

    def __init__(
        self, group: "GroupHost", parts: list[dict[str, Any]], gctx: GroupContext
    ) -> None:
        self._group = group
        self._service = group.service
        self._parts = as_known(self._service, parts)
        self._gctx = gctx

    def out_of_reach(self, creatures: Iterable[Any] = (), channel: str = "") -> str:
        """Which machine of these creatures, or of the channel, cannot act now."""
        needed = {self._part_of(one.creature_id)["graph_id"] for one in creatures}
        for part in self._parts:
            if part["graph_id"] in needed or _has(part, channel):
                if why := absence(part):
                    return f"{why}. Nothing was changed; try again when it is back."
        return ""

    async def control(
        self, creature_id: str, action: str, *, by_user: bool = False
    ) -> dict[str, Any]:
        """Start, stop, pause, resume or kill a creature.

        A machine that is away does what :data:`HOLDS` names once it is back; the
        creature is then ``waiting``. Until then start and resume take that back
        (``taken_back``); otherwise they need the machine.
        """
        member = self._gctx.engine._creatures[creature_id]
        notes = self._service._record.removed_creatures
        if not absence(self._part_of(creature_id)):
            try:
                async with notes.set_aside(creature_id):
                    return await self._on(creature_id, "control", action=action)
            except MachineLostError:
                if action not in HOLDS:
                    raise
        noted = notes.held_back(member.graph_id).get(creature_id)
        if noted in SESSION_STOPS and action == "start":
            keep_running(self._service, member.graph_id)
            notes.withdraw(creature_id)
            return {"taken_back": noted, "creature_id": creature_id}
        if noted in TAKES_BACK.get(action, ()):
            notes.withdraw(creature_id)
            return {"taken_back": noted, "creature_id": creature_id}
        if action not in HOLDS:
            raise ChangeRefused(self.out_of_reach([member]))
        if noted in ("stop", "kill", *SESSION_STOPS):
            raise ChangeRefused(f"creature {member.name!r} is not running")
        if noted == action:
            raise ChangeRefused(f"creature {member.name!r} is already paused")
        self._note(member, action=action, by_user=by_user)
        waiting = [{"name": member.name, "machine": member.machine}]
        return {HOLDS[action]: creature_id, "waiting": waiting}

    async def remove(
        self, creature_id: str, *, subtree: bool = False, by_user: bool = False
    ) -> dict[str, Any]:
        """Remove a creature; ``waiting`` are those that go when their machine is back,
        ``copies`` the copies of projects that stay."""
        going = [creature_id]
        if subtree:
            graph = self._gctx.graph
            going = [*reversed(descendants(graph, creature_id)), creature_id]
            # So that it starts nothing new while its team goes.
            if not absence(self._part_of(creature_id)):
                with suppress(ChangeRefused):
                    await self.control(creature_id, "stop")
        changed: list[str] = []
        waiting: list[dict[str, str]] = []
        copies: list[dict[str, str]] = []
        gone: set[str] = set()
        absent = self._absent_graphs(creature_id)
        try:
            if not subtree:
                await self._hand_over_elsewhere(creature_id)
            for one in going:
                member, heir = self._gctx.engine._creatures[one], self._heir_of(one)
                left = await self._remove_there(one)
                if left is None:
                    self._note(member, subtree=subtree, by_user=by_user)
                    waiting.append({"name": member.name, "machine": member.machine})
                    absent |= {member.graph_id}
                else:
                    changed += left["graph_ids"]
                    copies += left.get("copies", ())
                self._service.forget_creature(one)
                ids = (one, *member.former_ids)
                self._group.kin.removed(ids, heir, absent)
                gone.add(one)
        finally:
            team = {part["machine"] for part in self._parts}
            asked = {self._part_of(one)["machine"] for one in going}
            await list_now(self._service, team, needed=asked)
            self._note_empty(gone)
            await self._settle(changed)
        return {"waiting": waiting, "copies": copies}

    def _note_empty(self, gone: set[str]) -> None:
        """Have each part that lost its last creature be kept as a removed one."""
        listed = self._service._record.creatures
        for part in self._parts:
            own = {c["creature_id"] for c in part["creatures"] if not c["is_guest"]}
            there = listed.get(part["machine"], ())
            if own & gone and not any(c.graph_id == part["graph_id"] for c in there):
                part_removed(self._service, part["graph_id"])

    async def _remove_there(self, creature_id: str) -> dict[str, Any] | None:
        """Have its machine remove a creature: its answer, None when it is away."""
        if absence(self._part_of(creature_id)):
            return None
        try:
            return await self._on(creature_id, "remove")
        except MachineLostError:
            return None

    def _note(self, member: Any, **how: Any) -> None:
        """Have the machine of a creature do something to it once it is back."""
        record = self._service._record
        note = RemovedCreature(
            creature_id=member.creature_id,
            former_ids=frozenset(member.former_ids),
            name=member.name,
            machine=member.machine,
            process=record.processes.get(member.machine, ""),
            graph_id=self._part_of(member.creature_id)["graph_id"],
            **how,
        )
        record.removed_creatures.add(note)

    async def _hand_over_elsewhere(self, creature_id: str) -> None:
        """Give the children on other machines to the creator of a leaving creature.

        Its own machine does so with those it runs. Those on a machine that is away
        follow when it is back (:class:`KinAcrossMachines`).
        """
        graph, home = self._gctx.graph, self._part_of(creature_id)["machine"]
        heir = self._heir_of(creature_id)
        for child in children_of(graph, creature_id):
            part = self._part_of(child)
            if part["machine"] != home and not absence(part):
                await self._on(child, "adopt", parent_id=heir)

    def _absent_graphs(self, creature_id: str) -> set[str]:
        """The graphs of a creature's team that do not run or do not answer now."""
        silent = {part["graph_id"] for part in self._parts if absence(part)}
        return self._not_running(self._part_of(creature_id)["graph_id"]) | silent

    def _not_running(self, graph_id: str) -> set[str]:
        """The other graphs of a team that no connected machine runs."""
        team = self._service._record.team_of(self._service, graph_id)
        return team - graph_homes(self._service).keys() - {graph_id}

    def _heir_of(self, creature_id: str) -> str | None:
        """The creator of a creature, also one whose session does not run now."""
        creatures = self._part_of(creature_id)["creatures"]
        said = next(c for c in creatures if c["creature_id"] == creature_id)
        return self._gctx.graph.parent_links.get(creature_id) or said["parent_id"]

    async def create_channel(
        self, graph_id: str, name: str, **settings: Any
    ) -> dict[str, Any]:
        part = self._part_of(self._gctx.caller.creature_id)
        done = await self._ask(
            part, "create_channel", graph_id=graph_id, name=name, **settings
        )
        # A creature may be wired to it in the same call.
        part["channels"].append(
            {"name": name, **settings, "listeners": [], "senders": []}
        )
        return done

    async def update_channel(
        self, _graph_id: str, name: str, **settings: Any
    ) -> dict[str, Any]:
        done = {}
        for part in self._having(name):
            done = await self._ask(
                part, "update_channel", graph_id=part["graph_id"], name=name, **settings
            )
        return done

    async def delete_channel(self, graph_id: str, name: str) -> dict[str, Any]:
        """Delete a channel; ``waiting`` are the machines that do so when back."""
        changed: list[str] = []
        having = self._having(name)
        waiting = {p["graph_id"]: p["machine"] for p in having if absence(p)}
        absent = waiting.keys() | self._not_running(graph_id)
        note_deleted(self._service, graph_id, name, self._parts, absent)
        try:
            for part in having:
                here = part["graph_id"]
                if here in waiting:
                    continue
                try:
                    done = await self._ask(
                        part, "delete_channel", graph_id=here, name=name
                    )
                except MachineLostError:
                    note_deleted(self._service, graph_id, name, self._parts, {here})
                    waiting[here] = part["machine"]
                else:
                    changed += done["graph_ids"]
        finally:
            settled = await self._settle(changed)
        return {
            "delta_kind": _kind(settled),
            "waiting": sorted(set(waiting.values())),
        }

    async def wire(
        self,
        _graph_id: str,
        creature_id: str,
        channel: str,
        direction: str,
        *,
        caller_id: str = "",
        task_follows: bool = False,
    ) -> dict[str, Any]:
        """Declare the channel on the creature's machine where needed, then wire it.

        Who made a channel is known on that creature's machine. ``task_follows``: the
        creature is new and gets its first task next.
        """
        part = self._part_of(creature_id)
        graph_id, missing = part["graph_id"], not _has(part, channel)
        beside = [p for p in self._having(channel) if p["machine"] == part["machine"]]
        edge = {"creature_id": creature_id, "channel": channel, "direction": direction}
        if direction == "listen":
            await send_earlier(
                self._service,
                self._gctx.caller.graph_id,
                creature_id,
                channel,
                part["machine"],
                task_follows=task_follows,
            )
        if missing and beside:
            async with one_name(
                self._service, creature_id, graph=self._gctx.caller.graph_id
            ):
                done = await self._join_beside(beside[0], edge)
        else:
            if missing:
                info = self._gctx.graph.channels[channel]
                await self._ask(
                    part,
                    "create_channel",
                    graph_id=graph_id,
                    name=channel,
                    description=info.description,
                    closed=info.closed,
                )
            done = await self._ask(part, "wire", graph_id=graph_id, **edge)
        settled = await self._settle([])
        if settled.failures:
            raise KTError(
                f"it is wired, but messages do not pass between the machines yet: "
                f"{'; '.join(settled.failures)}. Wire it again to try once more."
            )
        return done

    async def unwire(
        self, creature_id: str, channel: str, direction: str, *, caller_id: str = ""
    ) -> dict[str, Any]:
        done = await self._on(
            creature_id, "unwire", channel=channel, direction=direction
        )
        return {"delta_kind": _kind(await self._settle(done["graph_ids"]))}

    async def read_channel(
        self, _graph_id: str, name: str, limit: int, *, before: str, around: str
    ) -> dict[str, Any]:
        """Read what the machines of the channel recorded, each message once."""
        # One more than asked for tells whether there are older ones.
        most = None if before or around else limit + 1
        rows = await self._service.channel_history(
            self._gctx.caller.graph_id, name, limit=most, recorded=True
        )
        found = pick_messages(rows, limit, before=before, around=around)
        absent = [absence(part) for part in self._having(name)]
        return {**found, "missing": [why for why in absent if why]}

    def output_wires(self, creature_id: str) -> list[dict[str, Any]]:
        edges = self._part_of(creature_id)["output_edges"]
        return [edge for edge in edges if edge["from"] == creature_id]

    async def wire_output(
        self, creature_id: str, target: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._on(creature_id, "wire_output", target=target)

    async def unwire_output(self, creature_id: str, edge_id: str) -> dict[str, Any]:
        return await self._on(creature_id, "unwire_output", edge_id=edge_id)

    async def tell(self, source: Any, target: Any, message: str, kind: str) -> bool:
        args = {
            "creature_id": target.creature_id,
            "sender": source.name,
            "from_guest": source.is_guest,
            "message": message,
            "message_id": generate_message_id(),
            "kind": kind,
        }
        answer = await self._group.deliver(target.machine, target.creature_id, args)
        return "to" in answer

    async def _join_beside(
        self, beside: Mapping[str, Any], edge: dict[str, str]
    ) -> dict[str, Any]:
        """Wire a creature to a channel of another part on its own machine.

        The two parts become one graph there. A user of the channel takes the other
        end for it, and gives an end it did not have back.
        """
        users = next(c for c in beside["channels"] if c["name"] == edge["channel"])
        role, back = (
            ("senders", "send")
            if edge["direction"] == "listen"
            else ("listeners", "listen")
        )
        has_end = users[role]
        other = (has_end or users["listeners"] or users["senders"])[0]
        done = await self._ask(
            beside, "wire", graph_id=beside["graph_id"], caller_id=other, **edge
        )
        if not has_end:
            given = {"creature_id": other, "channel": edge["channel"]}
            await self._ask(beside, "unwire", direction=back, **given)
        await self._service.list_creatures(nodes={beside["machine"]})
        return done

    async def _settle(self, changed: Iterable[str]) -> Settled:
        """Let links and subscriptions follow, and go on from what is there now."""
        settled = await settle(self._service, self._parts, changed)
        self._parts = settled.parts
        for part in self._parts:
            for one in part["creatures"]:
                member = self._gctx.engine._creatures.get(one["creature_id"])
                if member is not None:
                    member.graph_id = part["graph_id"]
        return settled

    def _part_of(self, creature_id: str) -> dict[str, Any]:
        for part in self._parts:
            if any(one["creature_id"] == creature_id for one in part["creatures"]):
                return part
        raise ChangeRefused(f"{creature_id!r} is no longer in your graph")

    def _having(self, channel: str) -> list[dict[str, Any]]:
        return [part for part in self._parts if _has(part, channel)]

    async def _on(self, creature_id: str, change: str, **args: Any) -> dict[str, Any]:
        part = self._part_of(creature_id)
        return await self._ask(part, change, creature_id=creature_id, **args)

    async def _ask(
        self, part: Mapping[str, Any], change: str, **args: Any
    ) -> dict[str, Any]:
        """Have the machine of a part do one step."""
        machine, service = part["machine"], self._service
        call = service.node_call(
            CHANGE,
            {"change": change, "args": args},
            node=machine,
            timeout=CHANGE_SECONDS,
        )
        try:
            return await while_heard(service._host, machine, call)
        except (NodeOperationError, ServiceNotAvailableError) as exc:
            raise ChangeRefused(too_old(machine)) from exc
        except (NodeLostError, RequestTimeoutError) as exc:
            raise MachineLostError(lost(machine)) from exc


def lost(machine: str) -> str:
    return (
        f"machine {machine!r} stopped answering, so it is not known whether this was "
        "done there; group_status shows it"
    )


def absence(part: Mapping[str, Any]) -> str:
    """That a part's machine is away or silent, empty while it is there."""
    if "away_since" in part:
        return f"machine {part['machine']!r} is away{away_since(part['away_since'])}"
    if part.get("silent"):
        return f"machine {part['machine']!r} does not answer"
    return ""


def _has(part: Mapping[str, Any], channel: str) -> bool:
    return any(one["name"] == channel for one in part["channels"])


def _kind(settled: Settled) -> str:
    return "split" if len(settled.groups) > 1 else "nothing"


__all__ = ["ClusterChanges", "MachineLostError", "absence", "lost"]
