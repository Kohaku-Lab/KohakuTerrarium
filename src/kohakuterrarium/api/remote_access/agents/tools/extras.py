"""What the user added for one agent, beside files and commands."""

from collections.abc import Callable
from typing import Any

from mcp.types import CallToolResult, TextContent, Tool
from starlette.types import Scope

from kohakuterrarium.api.remote_access.agents.store import Agent
from kohakuterrarium.api.remote_access.agents.tools.manager import Managers
from kohakuterrarium.api.remote_access.agents.tools.screen import AgentScreen
from kohakuterrarium.hosting.records import CALLER_SCOPE_KEY
from kohakuterrarium.mcp.sdk import made
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Extras:
    """The screen of each agent, and its place as a manager of KT."""

    def __init__(self, find: Callable[[str], Agent | None], managers: Managers) -> None:
        self._find = find
        self._managers = managers
        self._screens: dict[str, AgentScreen] = {}

    def _screen(self, agent: Agent) -> AgentScreen:
        if agent.id not in self._screens:
            self._screens[agent.id] = AgentScreen(agent.id, agent.name)
        return self._screens[agent.id]

    async def list(self, scope: Scope) -> list[Tool]:
        agent = self._find(scope[CALLER_SCOPE_KEY])
        if agent is None:
            return []
        tools = self._screen(agent).tools() if agent.screen else []
        if agent.manager:
            try:
                tools += await self._managers.tools(agent)
            except Exception as exc:  # noqa: BLE001 - its other tools still work
                logger.warning(
                    "No tools to manage KT", agent=agent.name, error=str(exc)
                )
        return tools

    async def call(
        self, scope: Scope, name: str, arguments: dict[str, Any]
    ) -> CallToolResult | None:
        agent = self._find(scope[CALLER_SCOPE_KEY])
        if agent is None:
            return None
        if name.startswith("computer_"):
            if not agent.screen:
                return _refused("The user has not given you a screen in KT.")
            return await self._screen(agent).call(name, arguments)
        if name.startswith("kt_"):
            if not agent.manager:
                return _refused("The user has not let you manage KT.")
            try:
                return await self._managers.call(agent, name, arguments)
            except Exception as exc:  # noqa: BLE001 - the agent is told why
                logger.warning("Managing KT failed", agent=agent.name, error=str(exc))
                return _refused(str(exc) or type(exc).__name__)
        return None

    async def forget(self, agent: Agent) -> None:
        """Take away everything of an agent that was removed."""
        screen = self._screens.pop(agent.id, None)
        if agent.screen or screen is not None:
            await (screen or AgentScreen(agent.id, agent.name)).forget()
        if agent.manager:
            await self._managers.dismiss(agent)

    async def stop_screen(self, agent_id: str) -> None:
        screen = self._screens.pop(agent_id, None)
        if screen is not None:
            await screen.stop()

    async def stop(self) -> None:
        """Shut every desk down; KT ends or the address was closed."""
        for agent_id in list(self._screens):
            await self.stop_screen(agent_id)


def _refused(text: str) -> CallToolResult:
    return made(
        CallToolResult, content=[TextContent(type="text", text=text)], isError=True
    )


__all__ = ["Extras"]
