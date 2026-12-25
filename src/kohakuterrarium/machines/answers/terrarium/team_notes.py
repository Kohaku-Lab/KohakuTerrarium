"""Tell the host that the team notes of a graph changed on a machine."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NAMESPACE = "terrarium.team"


class TeamNotesLink:
    """Side of a machine that runs creatures: which graphs go on elsewhere, and word of their changes.

    The host reads the notes themselves (``terrarium/multi_node/team.py``), so
    word that gets lost is made up for by the next one or the next connection.
    """

    def __init__(self, engine: Terrarium, lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        self._tasks: set[asyncio.Task] = set()
        engine._team_link = self

    def detach(self) -> None:
        for task in self._tasks:
            task.cancel()
        if self._engine._team_link is self:
            self._engine._team_link = None

    def linked(self, graph_id: str) -> bool:
        adapter = getattr(self._engine, "_broadcast_adapter", None)
        return adapter is not None and bool(adapter.links_of(graph_id))

    def changed(self, graph_id: str) -> None:
        task = asyncio.ensure_future(self._tell(graph_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _tell(self, graph_id: str) -> None:
        try:
            await self._node.notify(
                to_node=HOST_NODE_ID,
                namespace=NAMESPACE,
                type="changed",
                body={"graph_id": graph_id},
            )
        except Exception as exc:  # noqa: BLE001 - the host asks when it is back
            logger.debug("team notes not announced", graph=graph_id, error=str(exc))


class TeamNotesEar:
    """Host side: ``wake(graph_id)`` is called for every graph that changed."""

    def __init__(self, lab_node: LabNode, wake: Callable[[str], None]) -> None:
        self._node = lab_node
        self._wake = wake
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any] | None:
        graph_id = (msg.body or {}).get("graph_id")
        if msg.type == "changed" and isinstance(graph_id, str):
            self._wake(graph_id)
        return None


__all__ = ["TeamNotesEar", "TeamNotesLink"]
