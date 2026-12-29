"""KT as the OAuth server of its agents: who asks, the answer of the user, tokens."""

import secrets
import time
from collections.abc import Callable
from typing import Any

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.agents.desk import AgentDesk
from kohakuterrarium.api.remote_access.agents.paths import (
    ALLOW_PAGE,
    ISSUER,
    MCP_PATH,
)
from kohakuterrarium.api.remote_access.agents.signin.clients import (
    Client,
    Clients,
    shown_place,
)
from kohakuterrarium.api.remote_access.agents.store import (
    ACCESS_SECONDS,
    AgentStore,
    Tokens,
)
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_CODE_SECONDS = 60
_MAX_CODES = 20
_MAX_NAME = 60


class _Code(AuthorizationCode):
    """An allowed sign-in, from the answer of the user to the first tokens."""

    client: Client


def client_name(client: OAuthClientInformationFull) -> str:
    """What the program calls itself, in one short line."""
    name = "".join(ch for ch in client.client_name or "" if ch.isprintable())
    return " ".join(name.split())[:_MAX_NAME] or "Agent"


class SignIn(OAuthAuthorizationServerProvider[_Code, RefreshToken, AccessToken]):
    """The sign-in at one address."""

    def __init__(
        self,
        address: Address,
        desk: AgentDesk,
        store: AgentStore,
        clients: Clients,
        changed: Callable[[], None],
    ) -> None:
        self.origin = address.origin
        self.issuer = address.origin + ISSUER
        self._place = address.place
        self._desk = desk
        self._store = store
        self._clients = clients
        self._changed = changed
        self._codes: dict[str, _Code] = {}

    # Who asks

    async def get_client(self, client_id: str) -> Client | None:
        return await self._clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        self._clients.register(client_info)

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """Let the program wait for the computer; where its browser waits meanwhile."""
        if params.resource not in (None, self.origin + MCP_PATH):
            raise AuthorizeError("invalid_request", "this address is not KT's")
        details = (self, client, params)
        knock = self._desk.knock(
            client_name(client), shown_place(params.redirect_uri), details, self.origin
        )
        return f"{self.origin}{ALLOW_PAGE}#{knock.ticket}"

    def look(self, ticket: str) -> dict[str, Any]:
        """What the waiting browser shows, and where it goes after the answer."""
        knock = self._desk.look(ticket)
        if knock is None or knock.details[0] is not self:
            return {"state": "gone"}
        shown = {"state": knock.answer, "name": knock.name, "number": knock.number}
        if knock.answer == "waiting":
            return shown
        _, client, params = knock.details
        if knock.answer == "refused":
            answer = {"error": "access_denied"}
        else:
            answer = {"code": self._new_code(client, params)}
        goto = construct_redirect_uri(
            str(params.redirect_uri), **answer, state=params.state, iss=self.issuer
        )
        return {**shown, "goto": goto}

    def _new_code(self, client: Client, params: AuthorizationParams) -> str:
        now = time.time()
        self._codes = {c: v for c, v in self._codes.items() if v.expires_at > now}
        while len(self._codes) >= _MAX_CODES:
            del self._codes[next(iter(self._codes))]
        code = _Code(
            code=secrets.token_urlsafe(32),
            scopes=params.scopes or [],
            expires_at=now + _CODE_SECONDS,
            client_id=client.client_id,
            code_challenge=params.code_challenge,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=self.origin + MCP_PATH,
            client=client,
        )
        self._codes[code.code] = code
        return code.code

    # Tokens

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> _Code | None:
        return self._codes.get(authorization_code)

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: _Code
    ) -> OAuthToken:
        code = self._codes.pop(authorization_code.code, None)
        if code is None:
            raise TokenError("invalid_grant", "the code was used")
        described = code.client.model_dump(mode="json", exclude_none=True)
        agent, tokens = await run_in_io_executor(
            self._store.add,
            client_name(code.client),
            self._place,
            client=described,
            host=shown_place(code.redirect_uri),
            scope=" ".join(code.scopes),
        )
        logger.info("Agent signed in", agent=agent.name, host=agent.host)
        self._changed()
        return _answer(tokens)

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        agent = self._store.by_refresh(refresh_token, self._place)
        if agent is None:
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=agent.client_id,
            scopes=agent.scope.split(),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        agent = self._store.by_refresh(refresh_token.token, self._place)
        renewed = agent and await run_in_io_executor(
            self._store.renew, agent.id, refresh_token.token
        )
        if not renewed:
            raise TokenError("invalid_grant", "this agent was removed")
        return _answer(renewed[1])

    async def load_access_token(self, token: str) -> AccessToken | None:
        """The door looks at tokens itself."""
        return None

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """Agents are removed at the computer."""


def _answer(tokens: Tokens) -> OAuthToken:
    return OAuthToken(
        access_token=tokens.access,
        refresh_token=tokens.refresh,
        expires_in=ACCESS_SECONDS,
    )


__all__ = ["SignIn", "client_name"]
