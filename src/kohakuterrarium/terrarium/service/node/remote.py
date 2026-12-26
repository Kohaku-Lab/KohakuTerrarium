"""The caller's end of a node stream that runs behind a link."""

import math
import uuid
from collections import deque
from typing import Any

from kohakuterrarium.laboratory._internal.client import OperationUnknownError
from kohakuterrarium.laboratory._internal.protocol import too_old
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.laboratory.streams import StreamDemux
from kohakuterrarium.terrarium.service.limited import addressed
from kohakuterrarium.terrarium.service.node.link import (
    NAMESPACE,
    NodeLostError,
    pack_value,
    unpack_error,
    unpack_value,
)
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def ask_node(
    sender: Any, target: str, kind: str, body: dict[str, Any], timeout: float
) -> dict[str, Any]:
    """The body of the answer of a node, or the error it carries, raised."""
    try:
        reply = await sender.request(
            to_node=target,
            namespace=NAMESPACE,
            type=kind,
            body=body,
            timeout=timeout,
        )
    except OperationUnknownError as exc:
        raise NodeOperationError(str(exc)) from exc
    if isinstance(reply, dict) and isinstance(reply.get("failure"), dict):
        error = unpack_error(reply["failure"])
        if isinstance(error, NodeOperationError):
            raise NodeOperationError(too_old(target)) from error
        raise error
    if not isinstance(reply, dict):
        raise NodeLostError("the node gave no answer")
    return reply


class RemoteNodeStream(NodeStream):
    """Frames arrive in groups under one stream id; input goes back one by one."""

    def __init__(self, node: LabNode, demux: StreamDemux, target: str) -> None:
        self.setup = {}
        self._node = node
        self._demux = demux
        self._target = self.node = target
        self._stream_id = uuid.uuid4().hex
        self._queue = demux.register(self._stream_id, target_node=target)
        self._frames: deque[dict[str, Any]] = deque()
        self._ended = False
        self._failure: Exception | None = None

    @classmethod
    async def open(
        cls,
        node: LabNode,
        demux: StreamDemux,
        target: str,
        body: dict[str, Any],
        *,
        timeout: float,
    ) -> "RemoteNodeStream":
        stream = cls(node, demux, target)
        kind, body = addressed(target, "stream_start", body)
        try:
            body["stream_id"] = stream._stream_id
            stream.setup = (await ask_node(node, target, kind, body, timeout))["setup"]
        except BaseException:
            await stream.aclose()
            raise
        return stream

    def patience(self) -> float:
        patience_with = getattr(self._node, "patience_with", None)
        return math.inf if patience_with is None else patience_with(self._target)

    async def __anext__(self) -> dict[str, Any]:
        while not self._frames:
            if self._ended:
                failure, self._failure = self._failure, None
                raise failure or StopAsyncIteration
            group = await self._queue.get()
            self._frames.extend(group.get("frames") or ())
            if group.get("eof"):
                self._ended = True
                self._demux.unregister(self._stream_id)
                if group.get("disconnected"):
                    self._failure = NodeLostError(
                        f"the connection to {self._target} was lost",
                        node=self._target,
                    )
                elif group.get("failure"):
                    self._failure = unpack_error(group["failure"])
        return unpack_value(self._frames.popleft())

    def waiting(self, limit: int) -> list[dict[str, Any]]:
        count = min(limit, len(self._frames))
        return [unpack_value(self._frames.popleft()) for _ in range(count)]

    async def send(self, frame: dict[str, Any]) -> None:
        try:
            await self._node.notify(
                to_node=self._target,
                namespace=NAMESPACE,
                type="stream_input",
                body={"stream_id": self._stream_id, "frame": pack_value(frame)},
            )
        except KeyError:
            raise NodeLostError(
                f"{self._target} is not connected", node=self._target
            ) from None

    async def aclose(self) -> None:
        self._demux.unregister(self._stream_id)
        if self._ended:
            return
        self._ended = True
        try:
            await self._node.notify(
                to_node=self._target,
                namespace=NAMESPACE,
                type="stream_stop",
                body={"stream_id": self._stream_id},
            )
        except Exception as exc:  # noqa: BLE001 - a lost node has ended the stream
            logger.debug("stream stop not sent", node=self._target, error=str(exc))


__all__ = ["RemoteNodeStream", "ask_node"]
