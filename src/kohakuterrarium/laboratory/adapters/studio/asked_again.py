"""Tell the host that somebody had creatures of a worker ask again before changes."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NAMESPACE = "studio.settings"
ASK_AGAIN = "ask_again"


class AskAgainLink:
    """Side of a worker, which knows from the host that nobody is asked."""

    def __init__(self, engine: Terrarium, lab_node: LabNode) -> None:
        self._node = lab_node
        self._tasks: set[asyncio.Task] = set()
        engine.host_link = self

    def ask_again(self) -> None:
        task = asyncio.ensure_future(self._tell())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _tell(self) -> None:
        try:
            await self._node.notify(
                to_node=HOST_NODE_ID, namespace=NAMESPACE, type=ASK_AGAIN, body={}
            )
        except Exception as exc:  # noqa: BLE001 - the host keeps its setting then
            logger.warning("the host does not know to ask again", error=str(exc))


class AskAgainEar:
    """Side of the host: ``ask_again()`` is called when a worker says so."""

    def __init__(self, lab_node: LabNode, ask_again: Callable[[], None]) -> None:
        self._node = lab_node
        self._ask_again = ask_again
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any] | None:
        if msg.type == ASK_AGAIN:
            self._ask_again()
        return None


__all__ = ["AskAgainEar", "AskAgainLink"]
