"""Tell the host which graphs its node process runs, as soon as that changes."""

import asyncio
import time
from collections.abc import Callable, Mapping
from contextlib import nullcontext
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabLink, LabNode
from kohakuterrarium.machines.node.stirring import Stirring, only_reads
from kohakuterrarium.terrarium.creature.status_read import status_read
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.service.dto import creature_to_info
from kohakuterrarium.terrarium.service.wire import (
    pack_creature_info,
    pack_graph_topology,
)
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.together import until_next

logger = get_logger(__name__)

NAMESPACE = "terrarium.directory"

# How soon after a change nobody asked for the host hears of it, and how often a node
# at work reads the numbers that change by themselves.
SETTLE_SECONDS = 0.05
# Reading takes at most one part in this many of the time, up to the longest such pause.
_READING_SHARE = 5
_LONGEST_SETTLE = 0.25
LOOK_SECONDS = 1.0

# From an engine and a graph id, what Studio shows of the session: plain data.
Describe = Callable[[Terrarium, str], dict[str, Any]]
# What Studio shows of the node itself, as plain data.
About = Callable[[], dict[str, Any]]


def _nothing() -> dict[str, Any]:
    return {}


class DirectoryReporter:
    """Compares what the engine runs with what the host was told, and sends the rest.

    It reads that when something may have changed, see :class:`Stirring`.
    """

    def __init__(
        self,
        engine: Terrarium,
        lab_node: LabNode,
        describe: Describe,
        about: About = _nothing,
    ) -> None:
        self._engine = engine
        self._node = lab_node
        self._describe = describe
        self._about = about
        self.stirring = Stirring(engine)
        self._link = 0
        # Per graph, what the host was told and what that was read from.
        self._told: dict[str, dict[str, Any]] = {}
        self._told_about: dict[str, Any] = {}
        self._told_stirs = -1
        self._sending = asyncio.Lock()
        # Reports asked for so far, and those that a sent report covers.
        self._asked = 0
        self._covered = 0
        self._following: asyncio.Task | None = None
        # How long the last reading took, in seconds.
        self._took = 0.0

    def start(self) -> None:
        self._following = asyncio.create_task(self._follow())

    async def stop(self) -> None:
        if self._following is not None:
            self._following.cancel()
            await asyncio.gather(self._following, return_exceptions=True)
        self.stirring.end()

    async def _follow(self) -> None:
        news = self.stirring.news
        while True:
            try:
                await asyncio.wait_for(news.wait(), until_next(LOOK_SECONDS))
                # One report covers every change up to its beginning.
                pause = min(self._took * _READING_SHARE, _LONGEST_SETTLE)
                await asyncio.sleep(max(SETTLE_SECONDS, pause))
            except asyncio.TimeoutError:
                pass
            try:
                await self.stirring.look()
                if self._is_behind or self.stirring.is_due:
                    await self.report()
            except Exception:
                logger.exception("the host was not told what runs here")

    async def report_after(self) -> None:
        """:meth:`report` after a request, unless a node at rest has nothing to tell."""
        if self._is_behind or self.stirring.works:
            await self.report()

    def _link_now(self) -> int:
        """The number of the connection to the host, 0 without one."""
        return self._node.link if isinstance(self._node, LabLink) else 1

    @property
    def _is_behind(self) -> bool:
        """Whether the host may not know all that happened up to now."""
        link = self._link_now()
        return bool(link) and (
            link != self._link or self.stirring.count != self._told_stirs
        )

    async def report(self) -> None:
        """Send the graphs that differ from what the host knows.

        Calls that wait for a running report share the next one.
        """
        self._asked += 1
        mine = self._asked
        async with self._sending:
            if self._covered >= mine:
                return
            covers = self._asked
            link = self._link_now()
            if not link:
                return
            full = link != self._link
            self.stirring.reads()
            stirs = self.stirring.count
            began = time.perf_counter()
            with one_look():
                now = await self._read({} if full else self._told)
            self._took = time.perf_counter() - began
            about = self._about()
            changed: dict[str, Any] = {
                graph_id: one
                for graph_id, one in now.items()
                if full or one is not self._told.get(graph_id)
            }
            changed |= dict.fromkeys(self._told.keys() - now.keys())
            if stirs == self._told_stirs and (changed or about != self._told_about):
                # What changed untold may have changed more than is reported.
                self.stirring.count += 1
                stirs += 1
            if stirs == self._told_stirs and not full:
                self._covered = covers
                return
            await self._node.notify(
                to_node=HOST_NODE_ID,
                namespace=NAMESPACE,
                type="graphs",
                body={
                    "full": full,
                    "graphs": changed,
                    "about": about,
                    "stirs": stirs,
                },
            )
            self._told, self._told_about, self._link = now, about, link
            self._told_stirs = stirs
            self._covered = covers

    async def _read(self, told: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
        """Every graph; one that did not change is the entry of ``told`` itself."""
        packed: dict[str, list[dict[str, Any]]] = {}
        found = {}
        async with status_read(self._engine.list_creatures()):
            for info in map(creature_to_info, self._engine.list_creatures()):
                packed.setdefault(info.graph_id, []).append(pack_creature_info(info))
            for graph in self._engine.list_graphs():
                graph_id = graph.graph_id
                now = {
                    "topology": pack_graph_topology(graph),
                    "creatures": packed.get(graph_id, []),
                    "facts": self._describe(self._engine, graph_id),
                }
                before = told.get(graph_id)
                found[graph_id] = before if now == before else now
        return found


class ReportingNode:
    """The link of the node process: the host is up to date before each answer.

    What the host asks tells what may have changed.
    """

    def __init__(
        self,
        lab_node: Any,
        engine: Terrarium,
        describe: Describe,
        about: About = _nothing,
    ) -> None:
        self._node = lab_node
        self.reporter = DirectoryReporter(engine, lab_node, describe, about)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._node, name)

    def register_app_extension(self, namespace: str, handler: Any) -> None:
        async def answer(msg: AppMessage) -> Any:
            reads = only_reads(namespace, msg.type, msg.body)
            stirring = self.reporter.stirring
            with nullcontext() if reads else stirring.changing():
                reply = await handler(msg)
            if msg.request_id is not None:
                try:
                    await self.reporter.report_after()
                except Exception:
                    logger.exception("the host was not told what runs here")
            return reply

        self._node.register_app_extension(namespace, answer)


class DirectoryEar:
    """Host side: takes the reports of the node process into the directory."""

    def __init__(self, lab_node: LabNode, directory: OwnDirectory) -> None:
        self._node = lab_node
        self._directory = directory
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> None:
        if msg.sender_node == HOST_NODE_ID and msg.type == "graphs":
            self._directory.take(msg.body)


__all__ = ["NAMESPACE", "DirectoryEar", "DirectoryReporter", "ReportingNode"]
