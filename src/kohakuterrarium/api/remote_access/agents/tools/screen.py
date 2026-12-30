"""A screen for an agent: the places the user chose for computer use, a desk of its own."""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mcp.types import CallToolResult, ImageContent, TextContent, Tool

from kohakuterrarium.computer.access import COMPUTER_SERVICE
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.places.protocol import Desk, steps_of
from kohakuterrarium.computer.settings import load_settings
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.mcp.sdk import made
from kohakuterrarium.modules.tool.base import BaseTool, ToolContext, ToolResult
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.computer.session import ComputerSession

delete_desks_of = deferred("kohakuterrarium.computer.desks:delete_desks_of")
known_places = deferred("kohakuterrarium.computer.places.known:known_places")
open_session = deferred("kohakuterrarium.computer.session.session:ComputerSession")
look_tool = deferred("kohakuterrarium.builtins.tools.computer.look:ComputerLookTool")
do_tool = deferred("kohakuterrarium.builtins.tools.computer.do:ComputerDoTool")

logger = get_logger(__name__)


class AgentScreen:
    """The computers of one agent and its session in each (a ``ComputerAccess``)."""

    sees = True

    def __init__(self, agent_id: str, name: str) -> None:
        self._key = f"agent-{agent_id}"
        self._name = name
        self._sessions: dict[str, ComputerSession] = {}
        self._tools: list[BaseTool] = []

    def places(self) -> tuple[str, ...]:
        chosen = load_settings().places
        known = known_places() if chosen else {}
        return tuple(place for place in chosen if place in known)

    def session(self, place: str = "", programs: Any = None) -> "ComputerSession":
        places = self.places()
        if not places:
            raise PlaceUnavailableError(
                "no computer is chosen; the user can choose one in the settings"
            )
        place = place or places[0]
        if place not in places:
            raise PlaceUnavailableError(
                f"there is no place {place!r} here; there are {', '.join(places)}"
            )
        if place not in self._sessions:
            self._sessions[place] = open_session(known_places()[place], self._desk())
        return self._sessions[place]

    def _steps(self) -> frozenset[str]:
        return steps_of(known_places(), self.places())

    def _desk(self) -> Desk:
        network = load_settings().network
        return Desk(self._key, self._name, network=network, key=self._key)

    def tools(self) -> list[Tool]:
        """What the agent can do with a screen now; nothing without a chosen place."""
        if not self.places():
            return []
        return [
            made(
                Tool,
                name=tool.tool_name,
                description=tool.get_full_documentation(),
                inputSchema=tool.get_parameters_schema(),
            )
            for tool in self._own_tools()
        ]

    def _own_tools(self) -> list[BaseTool]:
        if not self._tools:
            self._tools = [
                look_tool(self.places),
                do_tool(self.places, kinds=self._steps),
            ]
        return self._tools

    async def call(self, name: str, args: dict[str, Any]) -> CallToolResult | None:
        """Run a tool of the screen; None when the name is not one."""
        tool = next((t for t in self._own_tools() if t.tool_name == name), None)
        if tool is None:
            return None
        # Every call of an outside agent was written knowing the answer before it.
        for session in self._sessions.values():
            session.round += 1
        context = ToolContext(
            agent_name=self._name,
            session=None,
            working_dir=Path.home(),
            runtime_services={COMPUTER_SERVICE: self},
        )
        return _answer(await tool.execute(args, context))

    async def stop(self) -> None:
        """Shut its desks down; what is on them stays for the next use."""
        sessions, self._sessions = list(self._sessions.values()), {}
        for session in sessions:
            session.closed = True
        results = await asyncio.gather(
            *(session.stop() for session in sessions), return_exceptions=True
        )
        for result in results:
            if isinstance(result, Exception):
                logger.warning("A desktop was not shut down", error=str(result))

    async def forget(self) -> None:
        """Delete its desks, also those of an earlier start of KT."""
        await self.stop()
        await delete_desks_of({self._key})


def _answer(result: ToolResult) -> CallToolResult:
    if result.error:
        content = [TextContent(type="text", text=result.error)]
        return made(CallToolResult, content=content, isError=True)
    if not isinstance(result.output, list):
        text = result.get_text_output()
        return CallToolResult(content=[TextContent(type="text", text=text)])
    content: list[TextContent | ImageContent] = []
    for part in result.output:
        if isinstance(part, TextPart):
            content.append(TextContent(type="text", text=part.text))
        elif isinstance(part, ImagePart):
            header, _, data = part.url.partition(";base64,")
            content.append(
                made(ImageContent, type="image", mimeType=header[5:], data=data)
            )
    return CallToolResult(content=content)


__all__ = ["AgentScreen"]
