"""Tell a creature on any machine what became of sessions: the host has the list."""

import asyncio
from collections.abc import Collection
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.client import ClientError
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.protocols import LabNode, LabRegistrar
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

known_sessions = deferred("kohakuterrarium.studio.persistence.known:known_sessions")

logger = get_logger(__name__)

NAMESPACE = "studio.sessions"
KNOWN = "known"

# The first look at a folder reads every session in it.
SECONDS = 60.0


class StudioSessionsHostAdapter:
    """Answers from the session folder of the account whose laboratory it is."""

    def __init__(self, session_dir: Path, lab_node: LabRegistrar) -> None:
        self._session_dir = session_dir
        self._node = lab_node
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        asked = [str(one) for one in (msg.body or {}).get("session_ids") or ()]
        found = await asyncio.to_thread(known_sessions, [self._session_dir], asked)
        return {"sessions": found}


class StudioSessionsLink:
    """The way from the engine a creature runs in to the list of the host."""

    def __init__(self, engine: Any, lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        engine._sessions_link = self

    def detach(self) -> None:
        if getattr(self._engine, "_sessions_link", None) is self:
            self._engine._sessions_link = None

    async def known(self, session_ids: Collection[str]) -> dict[str, dict[str, Any]]:
        """What the host knows of these sessions; empty when it does not answer."""
        try:
            reply = await self._node.request(
                to_node=HOST_NODE_ID,
                namespace=NAMESPACE,
                type=KNOWN,
                body={"session_ids": list(session_ids)},
                timeout=SECONDS,
            )
        except (ClientError, ConnectionError, TimeoutError) as exc:
            logger.info("the host does not tell of sessions", reason=str(exc))
            return {}
        return reply.get("sessions") or {}


__all__ = ["NAMESPACE", "StudioSessionsHostAdapter", "StudioSessionsLink"]
