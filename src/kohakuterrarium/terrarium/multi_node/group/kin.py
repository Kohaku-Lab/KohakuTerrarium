"""Creatures whose creator lives on another machine, as the host sees them.

The two graphs of such a pair are one team, so the host links them, and it tells
each machine which of its creatures have a creator or children elsewhere.
"""

import asyncio
from collections.abc import Collection, Iterable, Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, Any, NamedTuple

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import ServiceNotAvailableError
from kohakuterrarium.terrarium.multi_node.away.left_behind import is_due
from kohakuterrarium.terrarium.multi_node.bridges import end_subscriptions, hear_again
from kohakuterrarium.terrarium.multi_node.channels.replication import (
    drop_cluster_link,
    record_cluster_link,
)
from kohakuterrarium.terrarium.multi_node.group.looking import LooksAgain
from kohakuterrarium.terrarium.multi_node.group.node import CHANGE, KIN
from kohakuterrarium.terrarium.multi_node.group.returned import ReturnedMachines
from kohakuterrarium.terrarium.multi_node.record import Link
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )
    from kohakuterrarium.terrarium.service.dto import CreatureInfo

logger = get_logger(__name__)

TELL_SECONDS = 5.0

# Creature id -> its ``machines`` with kin, its ``creator``'s name, ``has_team``.
KinOnMachine = dict[str, dict[str, Any]]


class KinAcrossMachines:
    """Follows the creature lists of the connected machines."""

    def __init__(self, service: "MultiNodeTerrariumService") -> None:
        self._service = service
        self._links: set[Link] = set()
        self._now: dict[str, KinOnMachine] = {}
        # Without a machine that may hold what it was told in an earlier connection.
        self._told: dict[str, KinOnMachine] = {}
        self._telling: asyncio.Task[None] | None = None
        # The creatures that were counted last, by machine.
        self._counted: dict[str, list["CreatureInfo"]] = {}
        self._orphans: list[Orphan] = []
        self._returned = ReturnedMachines(service)
        self._again = LooksAgain(service)

    def returns(self, node: str) -> None:
        """A machine that was away listed its creatures; call before they are taken in."""
        self._returned.note(node)

    def forget(self, node: str) -> None:
        """Tell a machine anew, also when it is being told at this moment."""
        self._told.pop(node, None)

    def look_now(self) -> None:
        """Something is left to do on machines that are connected."""
        self._again.now()

    def is_behind(self) -> bool:
        """Whether a connected machine has a child to hand over, or was not told of a
        change."""
        return bool(self._orphans or self._untold())

    def follow(self) -> None:
        """Take in the last lists; machines are told of a change in the background."""
        there, away = self._there(), self._away()
        self._returned.compare()
        due = is_due(self._service) or self._returned.is_due()
        if due or self._again.is_left():
            self._again.later()
        if len(there) + len(away) < 2 and not self._told and not due:
            return
        self._counted = self._with_awaited(there | away)
        links, self._now = find_kin(self._counted)
        self._name_awaited(self._now)
        self._follow_links(links, there)
        heirs = self._service._record.heirs
        self._orphans = find_orphans(there, self._counted, heirs.known)
        late = {one.child for one in self._orphans}
        listed = [one for on in there.values() for one in on]
        heirs.settle(
            {one.graph_id for one in listed}
            - {one.graph_id for one in listed if one.creature_id in late}
        )
        if not (due or self.is_behind()):
            return
        self._again.later()
        if self._telling is None or self._telling.done():
            self._telling = asyncio.create_task(self._tell())

    def removed(
        self, ids: Collection[str], heir: str | None, absent: Collection[str]
    ) -> None:
        """A creature is gone; its children in the ``absent`` graphs follow later.

        They count as those of the heir from now on.
        """
        record = self._service._record
        record.heirs.add(ids, heir, absent)
        for known in (record.creatures, self._counted):
            for node, listed in known.items():
                known[node] = type(listed)(
                    (
                        replace(one, parent_creature_id=heir)
                        if one.graph_id in absent and one.parent_creature_id in ids
                        else one
                    )
                    for one in listed
                    if one.creature_id not in ids
                )

    async def settled(self) -> None:
        """Return once the machines were told what is known now."""
        while self._telling is not None and not self._telling.done():
            await asyncio.wait([self._telling])

    async def close(self) -> None:
        """Stop telling and looking."""
        await self._again.close()
        if self._telling is not None:
            self._telling.cancel()
            await asyncio.gather(self._telling, return_exceptions=True)

    def _there(self) -> dict[str, list["CreatureInfo"]]:
        """The creatures of each connected machine that listed them."""
        service, record = self._service, self._service._record
        return {
            node: [
                one
                for one in record.creatures.get(node, ())
                if service._home.get(one.creature_id) == node
            ]
            for node in service._remotes
            if node in record.listed
        }

    def _away(self) -> dict[str, list["CreatureInfo"]]:
        """The creatures of each machine that was away and has not listed them again."""
        record = self._service._record
        return {
            node: [
                one
                for one in record.creatures.get(node, ())
                if record.away.get(one.creature_id) == (node, one.graph_id)
            ]
            for node in record.left
            if node not in record.listed
        }

    def _with_awaited(
        self, known: dict[str, list["CreatureInfo"]]
    ) -> dict[str, list["CreatureInfo"]]:
        """Add those that ended with their machine's process and can be resumed."""
        record = self._service._record
        running = {one.creature_id for listed in known.values() for one in listed}
        everyone = {node: list(listed) for node, listed in known.items()}
        for node, graph in record.awaited:
            if record.is_elsewhere(graph, node):
                continue
            everyone.setdefault(node, []).extend(
                one
                for one in self._counted.get(node, ())
                if one.graph_id == graph and one.creature_id not in running
            )
        return everyone

    def _name_awaited(self, kin: dict[str, KinOnMachine]) -> None:
        """Name the machines whose part of a team no channel reaches yet."""
        for link in self._service._record.links:
            for node, graph_id in link:
                others = {machine for machine, _graph in link} - {node}
                for one in self._counted.get(node, ()) if others else ():
                    if one.graph_id == graph_id:
                        for machine in others:
                            _entry(kin.setdefault(node, {}), one.creature_id, machine)

    def _follow_links(self, links: set[Link], listed: Mapping[str, Any]) -> None:
        """Record new links; one is dropped only when both machines show it is gone.

        One in the host's record waits for a machine, or for a session to be resumed.
        """
        service, record = self._service, self._service._record
        waiting = record.links
        for link in links:
            connected = all(
                end[0] in listed and end not in record.not_whole for end in link
            )
            new = link not in self._links or link not in service._cluster_links
            if connected and new and link not in waiting:
                record_cluster_link(service, link)
                service.team_sync.wake(next(iter(link))[1])
        gone = {
            link
            for link in self._links - links
            if link not in waiting and all(node in listed for node, _graph in link)
        }
        for link in gone & service._cluster_links:
            drop_cluster_link(service, link)
        self._links = (self._links - gone) | links

    def _untold(self) -> list[str]:
        return [
            node
            for node, kin in self._now.items()
            if node in self._service._remotes and self._told.get(node) != kin
        ]

    async def _tell(self) -> None:
        """Do what was left behind, settle the teams of machines that are back, hand
        over orphans, tell machines what changed.

        What fails is done after the next list.
        """
        if is_due(self._service):
            await hear_again(self._service)
        if self._returned.is_due():
            await self._returned.settle()
        await end_subscriptions(self._service)
        failed: set[str] = set()
        tried: set[str] = set()
        while True:
            if self._returned.is_due():
                await self._returned.settle()
            if orphans := [one for one in self._orphans if one.child not in tried]:
                tried |= {one.child for one in orphans}
                for one in orphans:
                    await self._hand_over(one)
                await self._service.list_creatures(
                    nodes={one.machine for one in orphans}
                )
                continue
            waiting = [node for node in self._untold() if node not in failed]
            if not waiting:
                return
            node, service = waiting[0], self._service
            kin = self._told[node] = self._now[node]
            call = service.node_call(KIN, {"kin": kin}, node=node, timeout=TELL_SECONDS)
            try:
                await while_heard(service._host, node, call)
            except (NodeOperationError, ServiceNotAvailableError):
                logger.debug("machine does not take kin", node=node)
            except Exception as exc:  # noqa: BLE001 - it is told after the next list
                logger.info("machine not told of its kin", node=node, error=str(exc))
                failed.add(node)
                self.forget(node)

    async def _hand_over(self, orphan: "Orphan") -> None:
        """Have the machine of a child give it to the heir of its creator."""
        node, service = orphan.machine, self._service
        args = {"creature_id": orphan.child, "parent_id": orphan.heir}
        body = {"change": "adopt", "args": args}
        call = service.node_call(CHANGE, body, node=node, timeout=TELL_SECONDS)
        try:
            await while_heard(service._host, node, call)
        except Exception as exc:  # noqa: BLE001 - it is tried after the next list
            logger.info("child not handed over", child=orphan.child, error=str(exc))


class Orphan(NamedTuple):
    """A creature whose creator was removed while its machine was out of reach."""

    machine: str
    child: str
    heir: str | None


def find_orphans(
    there: Mapping[str, Iterable["CreatureInfo"]],
    known: Mapping[str, Iterable["CreatureInfo"]],
    heirs: Mapping[str, str | None],
) -> list[Orphan]:
    """The creatures in ``there`` whose creator is gone, with who has them now."""
    alive = {
        one_id
        for listed in known.values()
        for one in listed
        for one_id in (one.creature_id, *one.former_ids)
    }
    found = []
    for node, listed in there.items():
        for one in listed:
            above, passed = one.parent_creature_id, set()
            while above in heirs and above not in alive and above not in passed:
                passed.add(above)
                above = heirs[above]
            if passed:
                found.append(Orphan(node, one.creature_id, above))
    return found


def find_kin(
    listed: Mapping[str, Iterable["CreatureInfo"]],
) -> tuple[set[Link], dict[str, KinOnMachine]]:
    """The links between graphs, and the kin of each machine's creatures."""
    places = {one.creature_id: (node, one) for node, on in listed.items() for one in on}
    now = {old: cid for cid, (_node, one) in places.items() for old in one.former_ids}
    links: set[Link] = set()
    kin: dict[str, KinOnMachine] = {node: {} for node in listed}
    for cid, (node, one) in places.items():
        parent_id = one.parent_creature_id
        above = places.get(parent_id or "") or places.get(now.get(parent_id, ""))
        if above is None or above[0] == node:
            continue
        machine, parent = above
        links.add(frozenset({(node, one.graph_id), (machine, parent.graph_id)}))
        _entry(kin[node], cid, machine)["creator"] = parent.name
        _entry(kin[machine], parent.creature_id, node)["has_team"] = True
    return links, kin


def _entry(on_machine: KinOnMachine, creature_id: str, machine: str) -> dict[str, Any]:
    empty = {"machines": [], "creator": "", "has_team": False}
    entry = on_machine.setdefault(creature_id, empty)
    entry["machines"] = sorted({*entry["machines"], machine})
    return entry


__all__ = ["KinAcrossMachines", "Orphan", "find_kin", "find_orphans"]
