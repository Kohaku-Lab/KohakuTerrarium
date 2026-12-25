"""Have one machine hear a channel of another; the host asks it to."""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NAMESPACE = "terrarium.broadcast"
# The questions of the machines to the host about their teams.
GROUP_NAMESPACE = "terrarium.group"
REQUEST_SECONDS = 30.0


class SubscribesOthers:
    """Tells the machines of a laboratory which channels to hear; runs none itself."""

    def __init__(self, lab_node: Any) -> None:
        self._node = lab_node

    async def proxy_subscribe(
        self,
        proxy_node: str,
        peer_node: str,
        graph_id: str,
        channel: str,
        target_graph_id: str,
        others: Collection[str] = (),
    ) -> None:
        """Ask ``proxy_node`` to feed its ``target_graph_id`` from ``peer_node``.

        ``others`` are graphs there that begin to hear the same with it: no message
        reaches one of them alone.
        """
        resp = await self._node.request(
            to_node=proxy_node,
            namespace=NAMESPACE,
            type="proxy_subscribe",
            body={
                "peer": peer_node,
                "graph_id": graph_id,
                "channel": channel,
                "target_graph_id": target_graph_id,
                "others": sorted(others),
            },
            timeout=REQUEST_SECONDS,
        )
        if isinstance(resp, dict) and "error" in resp:
            raise RuntimeError(
                f"proxy_subscribe failed on {proxy_node}: {resp['error']}"
            )

    async def proxy_unsubscribe(
        self,
        proxy_node: str,
        peer_node: str,
        graph_id: str,
        channel: str,
        target_graph_id: str,
    ) -> None:
        try:
            await self._node.request(
                to_node=proxy_node,
                namespace=NAMESPACE,
                type="proxy_unsubscribe",
                body={
                    "peer": peer_node,
                    "graph_id": graph_id,
                    "channel": channel,
                    "target_graph_id": target_graph_id,
                },
                timeout=REQUEST_SECONDS,
            )
        except Exception:
            logger.debug(
                "proxy_unsubscribe RPC failed",
                proxy=proxy_node,
                peer=peer_node,
                graph_id=graph_id,
                channel=channel,
            )


__all__ = ["GROUP_NAMESPACE", "NAMESPACE", "REQUEST_SECONDS", "SubscribesOthers"]
