"""The MCP servers of a starting agent, connected beside the start."""

import asyncio
import time
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.agent.mcp import (
    connect_servers,
    inject_mcp_tools_into_prompt,
    register_tools_for_servers,
)
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long the first turn waits for a server that names no connect_timeout.
FIRST_TURN_WAIT_S = 20.0


class McpStart:
    """Connects the configured servers while the agent is already there.

    The first turn waits for them (:meth:`wait`). A server that takes longer is
    named in the prompt as still connecting and is offered when it answers.
    """

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        self._waited = False
        # False once somebody wrote a whole prompt of their own meanwhile.
        self.lists_servers = True
        self._task = asyncio.create_task(
            connect_servers(agent, self._offer), name=f"mcp_start_{agent.config.name}"
        )

    def _offer(self) -> None:
        """Give the agent the meta-tools and the prompt section of its servers."""
        register_tools_for_servers(self._agent)
        if self.lists_servers:
            inject_mcp_tools_into_prompt(self._agent)

    async def wait(self) -> None:
        """Hold the first turn until every server answered or its time is over."""
        if self._waited or self._task.done():
            return
        self._waited = True
        waiting = {"request_id": uuid4().hex, "request_started_at": time.time()}
        await self._show({**waiting, "sequence": 1, "phase": "mcp"})
        try:
            await asyncio.wait({self._task}, timeout=self._patience())
        finally:
            if not self._task.done():
                logger.info(
                    "Turn goes on without an MCP server",
                    agent_name=self._agent.config.name,
                )
                self._offer()
            await self._show({**waiting, "sequence": 2, "phase": None})

    def _patience(self) -> float:
        servers = self._agent._mcp_manager.servers.values()
        given = [
            info.config.connect_timeout or 0.0
            for info in servers
            if info.status == "connecting"
        ]
        return max([FIRST_TURN_WAIT_S, *given])

    async def _show(self, payload: dict[str, Any]) -> None:
        await self._agent.output_router.emit(
            OutputEvent(type="model_recovery", surface="status", payload=payload)
        )

    async def close(self) -> None:
        """End the connections that are still being made."""
        self._task.cancel()
        await asyncio.wait({self._task})
