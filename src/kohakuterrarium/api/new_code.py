"""Brings the code of updated packages into use.

A process that has loaded code which was replaced keeps it. Creatures with such code start
again, by themselves as soon as nothing would be lost by it, or when their user says so.
This server forgets the modules it has loaded itself, so that the next use loads the new.
"""

import asyncio
from typing import Any

from kohakuterrarium.api.deps import live_nodes, live_services
from kohakuterrarium.machines.node.apart.keeper import READY
from kohakuterrarium.machines.node.apart.node import ApartNode
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.machines.node.old_code import OldCode
from kohakuterrarium.packages.in_use import (
    changed_at,
    forget_code,
    is_installing,
    old_code,
)
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.identity.node_settings import can_separate
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.together import until_next

is_connecting = deferred("kohakuterrarium.studio.setup.connect.kept:is_connecting")
is_at_work = deferred("kohakuterrarium.studio.setup.installs:is_at_work")

logger = get_logger(__name__)

kinds = deferred_module("kohakuterrarium.studio.node.losses")

LOOK_SECONDS = 5.0
#: A loss in the creatures of another account, which are not named.
OTHERS = "others"


class NewCode:
    """Follows the installed packages and the nodes of the app with this ``state``."""

    def __init__(self, state: Any) -> None:
        self._state = state
        self._changed: Any = None
        # What this process itself still runs, when it was looked at last.
        self._here: dict[str, list[str]] = {"packages": [], "libraries": []}
        # By account: the packages and the process that were asked about last.
        self._asked: dict[int | None, Any] = {}
        # By account: the packages for which the creatures started again by themselves.
        self._started: dict[int | None, Any] = {}
        self._quiet: set[int | None] = set()

    async def follow(self) -> None:
        """Look every few seconds, until it is cancelled."""
        while True:
            await asyncio.sleep(until_next(LOOK_SECONDS))
            try:
                await self.look()
            except Exception:  # noqa: BLE001 - the next look may do better
                logger.exception("whether code of packages is old is not known")

    async def look(self) -> None:
        """Find nodes with old code, and restart those where nothing would be lost."""
        changed = await asyncio.to_thread(changed_at)
        if changed != self._changed and await asyncio.to_thread(is_installing):
            return
        nodes = live_nodes(self._state)
        for known in (self._asked, self._started):
            for gone in known.keys() - nodes.keys():
                del known[gone]
        apart = {
            user: node for user, node in nodes.items() if isinstance(node, ApartNode)
        }
        here = {user: node for user, node in nodes.items() if user not in apart}
        await self._look_here(here, changed)
        self._changed = changed
        looks = (self._look_apart(user, node, changed) for user, node in apart.items())
        for error in await asyncio.gather(*looks, return_exceptions=True):
            if isinstance(error, Exception):
                # It ended or is busy; it is asked again.
                logger.debug("a node did not tell of its code", error=str(error))

    async def restart(self, node: HostNode) -> None:
        """Start the creatures of ``node`` again now, whatever that ends."""
        if isinstance(node, ApartNode):
            await node.keeper.restart()
        else:
            await self._state.account_mode.reopen(forget_code)
            self._here["packages"] = []
        node.old_code = OldCode(at_next_start=self._here["libraries"])

    async def losses(self, node: HostNode) -> list[dict[str, Any]]:
        """What a restart of the creatures of ``node`` ends for good."""
        if isinstance(node, ApartNode):
            if node.keeper.status.state != READY:
                return []
            return await ask_here(node.service, "node.losses")
        return (await self._losses_here(live_nodes(self._state))).get(id(node), [])

    async def _look_apart(
        self, user: int | None, node: ApartNode, changed: Any
    ) -> None:
        status = node.keeper.status
        if status.state != READY:
            if status.pid is None:
                node.old_code = OldCode()
            return
        if self._asked.get(user) != (asked := (changed, status.pid)):
            found = await ask_here(node.service, "node.old_code")
            old = [*found["packages"], *found["libraries"]]
            # What is old again after it started for that writes its own code.
            packages = old if self._started.get(user) != changed else []
        else:
            packages = node.old_code.packages
        lost = await self.losses(node) if packages else []
        node.old_code = OldCode(packages, lost, self._here["libraries"])
        self._asked[user] = asked
        if packages and self._may_start(user, not lost, changed):
            logger.info(
                "the creatures start again with the new code of packages",
                packages=packages,
            )
            await self.restart(node)

    async def _look_here(self, nodes: dict[int | None, HostNode], changed: Any) -> None:
        """Look at this process, and at the creatures that run in it."""
        if changed != self._changed:
            self._here = await asyncio.to_thread(old_code)
        packages, libraries = self._here["packages"], self._here["libraries"]
        if packages and not nodes:
            if any(map(local_service, live_services(self._state))) or _sets_up():
                return
            await asyncio.to_thread(forget_code)
            self._here["packages"] = []
            return
        # In the app on a phone the user has it before them.
        by_hand = not can_separate()
        losses = await self._losses_here(nodes) if packages else {}
        for node in nodes.values():
            lost = losses.get(id(node), [])
            node.old_code = OldCode(packages, lost, libraries, by_hand)
        if (
            packages
            and not by_hand
            and self._may_start(None, not any(losses.values()), changed)
        ):
            logger.info(
                "the creatures start again with the new code of packages",
                packages=packages,
            )
            await self.restart(next(iter(nodes.values())))

    async def _losses_here(
        self, nodes: dict[int | None, HostNode]
    ) -> dict[int, list[dict[str, Any]]]:
        """By node, what ends when the creatures in this process start again."""
        setup = []
        if _sets_up():
            setup = [{"kind": kinds.JOB, "creature": "", "name": "", "why": "a setup"}]
        found = {
            id(node): [*await ask_here(node.service, "node.losses"), *setup]
            for node in nodes.values()
            if not isinstance(node, ApartNode)
        }
        with_some = {node for node, losses in found.items() if losses}
        others = [{"kind": OTHERS, "creature": "", "name": "", "why": "others"}]
        return {
            node: losses + (others if with_some - {node} else [])
            for node, losses in found.items()
        }

    def _may_start(self, user: int | None, quiet: bool, changed: Any) -> bool:
        """Whether nothing would be lost at two looks in a row; once for each change."""
        was_quiet = user in self._quiet
        (self._quiet.add if quiet else self._quiet.discard)(user)
        if not (quiet and was_quiet) or self._started.get(user) == changed:
            return False
        self._quiet.discard(user)
        self._started[user] = changed
        return True


def _sets_up() -> bool:
    """Whether this process connects a model, or installs a program for one."""
    return is_connecting() or is_at_work()


__all__ = ["LOOK_SECONDS", "OTHERS", "NewCode"]
