"""Let whoever manages the KT of an account ask its host for what other machines run."""

from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabNode, LabRegistrar
from kohakuterrarium.terrarium.service.node.link import pack_error, unpack_error
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NAMESPACE = "studio.manage"

# Does what is asked for, given its name and its arguments.
Answer = Callable[[str, Mapping[str, Any]], Awaitable[Any]]


class StudioManageHostAdapter:
    """Answers on the host. Managers live on this computer, so no worker is served."""

    def __init__(self, lab_node: LabRegistrar) -> None:
        self._node = lab_node
        #: Set by the server.
        self.answer: Answer | None = None
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        try:
            if msg.sender_node != HOST_NODE_ID:
                raise PermissionError("only this computer manages its KT")
            if self.answer is None:
                raise RuntimeError("nobody answers managers here")
            return {"answer": await self.answer(msg.type, msg.body or {})}
        except Exception as exc:  # noqa: BLE001 - the asker is told what was wrong
            logger.info("a manager was refused", asked=msg.type, reason=str(exc))
            return {"failed": pack_error(exc)}


class StudioManageLink:
    """The way from the engine that managers live in to its host."""

    def __init__(self, engine: Any, lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        engine._manage_link = self

    def detach(self) -> None:
        if getattr(self._engine, "_manage_link", None) is self:
            self._engine._manage_link = None

    @property
    def has_peers(self) -> bool:
        """Whether there are other machines, connected or away."""
        wires = getattr(self._engine, "_output_wire_adapter", None)
        return wires is not None and wires.has_peers

    async def ask(self, what: str, args: Mapping[str, Any], seconds: float) -> Any:
        """Have the host do ``what``; its errors arrive as their own class."""
        reply = await self._node.request(
            to_node=HOST_NODE_ID,
            namespace=NAMESPACE,
            type=what,
            body=dict(args),
            timeout=seconds,
        )
        if "failed" in reply:
            raise unpack_error(reply["failed"])
        return reply["answer"]


__all__ = ["NAMESPACE", "StudioManageHostAdapter", "StudioManageLink"]
