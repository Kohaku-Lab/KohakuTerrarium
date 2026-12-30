"""An agent that may manage KT: a Symbiont that comes through its own tools."""

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from mcp.types import CallToolResult, TextContent, Tool

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.remote_access.agents.store import Agent
from kohakuterrarium.errors import KTError
from kohakuterrarium.mcp.sdk import made

if TYPE_CHECKING:
    from kohakuterrarium.api.managers.keeper import Keeper

_NEWS = "kt_news"
_LONGEST_WAIT = 25
_FIRST = 20
_NEWS_TOOL = made(
    Tool,
    name=_NEWS,
    description=(
        "What is new for you: words of the user from your page in KT, answers to what "
        "you sent, and what the sessions you follow did. Use it when you wait for an "
        "answer, and before you say that you are done."
    ),
    inputSchema={
        "type": "object",
        "properties": {
            "wait": {
                "type": "number",
                "minimum": 0,
                "maximum": _LONGEST_WAIT,
                "default": 0,
                "description": "Seconds to wait when there is nothing new yet.",
            }
        },
        "additionalProperties": False,
    },
)


def _account(user_id: int) -> User | None:
    """The account an agent manages, as long as it may run this KT."""
    with connection() as conn:
        user = get_user_by_id(conn, user_id)
    return user if user and user.is_active and user.role == "admin" else None


class Managers:
    """Asks the Symbionts of an account in the name of an agent."""

    def __init__(self, keeper: "Callable[[], Keeper]") -> None:
        self._keeper = keeper
        # How far each one has read its news.
        self._read: dict[str, dict[str, Any]] = {}

    async def _ask(self, agent: Agent, operation: str, **args: Any) -> Any:
        user = None
        if agent.user_id is not None:
            user = await run_in_io_executor(_account, agent.user_id)
            if user is None:
                raise KTError("The account this agent manages is closed.")
        symbionts = self._keeper().of(user)
        return await symbionts.ask(operation, symbiont_id=agent.manager, **args)

    async def _request(self, agent: Agent, verb: str, body: dict[str, Any]) -> Any:
        return await self._ask(agent, "request", name=agent.name, verb=verb, body=body)

    async def seat(self, agent: Agent) -> None:
        """Give it its place, so that the user sees it at once."""
        await self._ask(agent, "seat", name=agent.name)

    async def dismiss(self, agent: Agent) -> None:
        """End its place; what it did is kept."""
        self._read.pop(agent.manager, None)
        await self._ask(agent, "dismiss")

    async def tools(self, agent: Agent) -> list[Tool]:
        specs = (await self._request(agent, "tools", {}))["tools"]
        return [
            *(
                made(
                    Tool,
                    name=spec["name"],
                    description=spec["description"],
                    inputSchema=spec["parameters"],
                )
                for spec in specs
            ),
            _NEWS_TOOL,
        ]

    async def call(
        self, agent: Agent, name: str, args: dict[str, Any]
    ) -> CallToolResult:
        if name == _NEWS:
            return _said(await self._news(agent, float(args.get("wait") or 0)))
        answer = await self._request(agent, "call", {"tool": name, "args": args})
        return _said(answer["text"], failed=answer["failed"])

    async def _news(self, agent: Agent, wait: float) -> str:
        cursor = self._read.get(agent.manager)
        if cursor is None:
            self._read[agent.manager] = (
                await self._ask(agent, "seat", name=agent.name)
            )["cursor"]
            found = await self._request(agent, "read", {"last": _FIRST})
        else:
            body = {"cursor": cursor, "timeout": min(wait, _LONGEST_WAIT)}
            found = await self._request(agent, "wait", body)
            self._read[agent.manager] = found["cursor"]
        messages = found["messages"]
        if not messages:
            return "Nothing new."
        return json.dumps(messages, ensure_ascii=False, default=str)


def _said(text: str, *, failed: bool = False) -> CallToolResult:
    return made(
        CallToolResult, content=[TextContent(type="text", text=text)], isError=failed
    )


__all__ = ["Managers"]
