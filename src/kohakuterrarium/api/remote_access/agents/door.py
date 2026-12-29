"""The agents' door: in front of the gate, and never a way to KT itself.

It answers the paths of :mod:`.paths` and nothing else; every other request is the gate's.
"""

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kohakuterrarium.api.remote_access.agents import paths
from kohakuterrarium.api.remote_access.agents.store import Agent
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.hosting.records import SECRET_HEADER
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.agents.agents import Agents

sign_in_app = deferred(
    "kohakuterrarium.api.remote_access.agents.signin.app:sign_in_app"
)

_SIGN_IN = frozenset(
    {
        paths.TOKEN_PATH,
        paths.REGISTER_PATH,
        paths.START_PAGE,
        paths.ALLOW_PAGE,
        paths.WAIT_STEP,
        paths.SERVER_FACTS,
        paths.SERVER_FACTS + paths.ISSUER,
        paths.RESOURCE_FACTS,
        paths.RESOURCE_FACTS + paths.MCP_PATH,
    }
)


class AgentsDoor:
    """ASGI app of an entrance that agents may use as well."""

    def __init__(
        self,
        gate: EntranceGate,
        agents: "Agents",
        way_id: str,
        is_on: Callable[[], bool],
    ) -> None:
        self._gate = gate
        self._agents = agents
        self._way_id = way_id
        self._is_on = is_on
        self._sign_in: ASGIApp | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        app = self._app_for(scope)
        await app(scope, receive, send)

    def _app_for(self, scope: Scope) -> ASGIApp:
        gate = self._gate
        if scope["type"] != "http" or gate.closing or not self._is_on():
            return gate
        path, headers = scope["path"], Headers(scope=scope)
        by_key = path.startswith(f"{paths.MCP_PATH}/")
        if not (path == paths.MCP_PATH or by_key or path in _SIGN_IN):
            return gate
        if not gate.is_for_here(headers):
            return gate
        if path in _SIGN_IN:
            if self._sign_in is None:
                sign_in = self._agents.sign_in_at(self._way_id, gate.address)
                self._sign_in = sign_in_app(sign_in)
            return self._sign_in
        place, store = gate.address.place, self._agents.store
        header = headers.get(SECRET_HEADER)
        if header and not by_key:
            agent = store.by_key(header, place)
        elif by_key:
            agent = store.by_key(path.removeprefix(f"{paths.MCP_PATH}/"), place)
        else:
            kind, _, token = headers.get("authorization", "").partition(" ")
            is_bearer = kind.lower() == "bearer" and token
            agent = store.by_access(token.strip(), place) if is_bearer else None
        return self._refuse(by_key) if agent is None else self._let_in(agent)

    def _refuse(self, by_key: bool) -> ASGIApp:
        """Say where to sign in; an address with a wrong key leads nowhere."""
        headers = {"Cache-Control": "no-store"}
        if not by_key:
            facts = self._gate.address.origin + paths.RESOURCE_FACTS + paths.MCP_PATH
            headers["WWW-Authenticate"] = f'Bearer resource_metadata="{facts}"'
        return JSONResponse({"error": "invalid_token"}, 401, headers)

    def _let_in(self, agent: Agent) -> ASGIApp:
        async def tools(scope: Scope, receive: Receive, send: Send) -> None:
            messages: list[Message] = []

            async def noted() -> Message:
                """Pass the request on, and read what it asks for on the way."""
                message = await receive()
                if message["type"] == "http.request":
                    messages.append(message)
                    if not message.get("more_body"):
                        body = b"".join(m.get("body", b"") for m in messages)
                        messages.clear()
                        self._agents.note(agent, _called(body))
                return message

            await self._agents.workshop.serve(agent.id, scope, noted, send)

        async def run(scope: Scope, receive: Receive, send: Send) -> None:
            connections, at = self._agents.connections, self._gate.address.origin
            await connections.run(agent.id, tools, scope, receive, send, at)

        return run


def _called(body: bytes) -> tuple[str, dict[str, Any]] | None:
    """The tool a request calls, with its arguments."""
    try:
        request = json.loads(body)
        if request["method"] != "tools/call":
            return None
        params = request["params"]
        return str(params["name"]), dict(params.get("arguments") or {})
    except (ValueError, KeyError, TypeError, RecursionError):
        return None


__all__ = ["AgentsDoor"]
