"""Creatures whose creator lives on another machine, as the host sees them.

The two graphs of such a pair are one team, so the host links them, and it tells
each machine which of its creatures have a creator or children elsewhere.
"""

import asyncio
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.laboratory._internal.app.heard import while_heard
from kohakuterrarium.laboratory._internal.client import ServiceNotAvailableError
from kohakuterrarium.terrarium.multi_node.group.node import KIN
from kohakuterrarium.terrarium.multi_node.record import Link
from kohakuterrarium.terrarium.multi_node.replication import (
    drop_cluster_link,
    record_cluster_link,
)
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

    def forget(self, node: str) -> None:
        """A machine that left is told anew when it is back."""
        self._told.pop(node, None)

    def follow(self) -> None:
        """Take in the last lists; machines are told of a change in the background."""
        there, away = self._there(), self._away()
        if len(there) + len(away) < 2 and not self._told:
            return
        links, self._now = find_kin(there | away)
        self._follow_links(links, there)
        if self._untold() and (self._telling is None or self._telling.done()):
            self._telling = asyncio.create_task(self._tell())

    async def settled(self) -> None:
        """Return once the machines were told what is known now."""
        while self._telling is not None and not self._telling.done():
            await asyncio.wait([self._telling])

    async def close(self) -> None:
        """Stop telling."""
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
        """The creatures of each machine that is away, as it listed them last."""
        record = self._service._record
        return {
            node: [
                one
                for one in record.creatures.get(node, ())
                if record.away.get(one.creature_id) == (node, one.graph_id)
            ]
            for node in record.left
            if node not in self._service._remotes
        }

    def _follow_links(self, links: set[Link], listed: Mapping[str, Any]) -> None:
        """Record new links; one is dropped only when both machines show it is gone.

        One in the host's record waits for a machine, or for a session to be resumed.
        """
        service, waiting = self._service, self._service._record.links
        for link in links:
            connected = all(node in listed for node, _graph in link)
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
        """Tell every machine what changed; one that fails is told after the next list."""
        failed: set[str] = set()
        while waiting := [node for node in self._untold() if node not in failed]:
            node, service = waiting[0], self._service
            kin = self._now[node]
            call = service.node_call(KIN, {"kin": kin}, node=node, timeout=TELL_SECONDS)
            try:
                await while_heard(service._host, node, call)
            except (NodeOperationError, ServiceNotAvailableError):
                logger.debug("machine does not take kin", node=node)
            except Exception as exc:  # noqa: BLE001 - it is told after the next list
                logger.info("machine not told of its kin", node=node, error=str(exc))
                failed.add(node)
                continue
            self._told[node] = kin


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


__all__ = ["KinAcrossMachines", "find_kin"]
