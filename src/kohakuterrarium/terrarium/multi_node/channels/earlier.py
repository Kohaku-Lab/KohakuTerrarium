"""Sending a machine what the others recorded of a channel that its creature will join."""

from typing import TYPE_CHECKING

from kohakuterrarium.laboratory._internal.client import (
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.terrarium.attention.earlier import LOOK_BACK
from kohakuterrarium.terrarium.multi_node.group.node import EARLIER
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

SECONDS = 10.0


async def send_earlier(
    service: "MultiNodeTerrariumService",
    graph_id: str,
    creature_id: str,
    channel: str,
    node: str,
    *,
    task_follows: bool = False,
) -> None:
    """Have ``node`` know the last messages of ``channel`` in the session of ``graph_id``
    before it wires ``creature_id``. Without them the creature is told to look itself.
    """
    try:
        rows = await service.channel_history(
            graph_id, channel, limit=LOOK_BACK, recorded=True
        )
        args = {"creature_id": creature_id, "channel": channel, "rows": rows}
        await service.node_call(
            EARLIER, {**args, "task_follows": task_follows}, node=node, timeout=SECONDS
        )
    except (
        KeyError,
        NodeLostError,
        NodeOperationError,
        RequestTimeoutError,
        ServiceNotAvailableError,
    ) as exc:
        logger.debug("Earlier messages were not sent", channel=channel, error=str(exc))


__all__ = ["send_earlier"]
