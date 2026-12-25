"""Single-use tickets that log in one WebSocket of a page from another address.

A browser cannot send login headers with a WebSocket, and a login in the URL would
end up in logs. The page asks for a ticket with an ordinary request and opens the
socket with it. A ticket is good for one socket path, one use and a few seconds, and
gives the socket the rights of the request that asked for it. A paired device's ticket
is good for that device only, at the entrance it came through; one of a paired page
names that page, which the check of pages compares.
"""

import secrets
import time
from dataclasses import dataclass
from urllib.parse import unquote

from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.gates.entrance_mark import PairedDevice, device_of
from kohakuterrarium.api.auth.gates.page_mark import PairedPage

TICKET_PARAM = "kt_ticket"
TICKET_SECONDS = 30
# ASGI scope entry holding the ticket a socket was opened with.
TICKET_SCOPE_KEY = "kohakuterrarium.socket_ticket"


@dataclass(frozen=True)
class SocketTicket:
    """What one socket may do: its path, user and device, and whether as administrator.

    ``login`` names the login that asked for it.
    """

    path: str
    user_id: int | None
    admin_token: bool
    device: PairedDevice | None
    page: PairedPage | None
    login: str
    expires_at: float


class SocketTickets:
    """The tickets of one application that nobody has used yet."""

    def __init__(self) -> None:
        self._waiting: dict[str, SocketTicket] = {}

    def issue(
        self,
        path: str,
        user: User | None,
        *,
        admin_token: bool,
        device: PairedDevice | None = None,
        page: PairedPage | None = None,
        login: str = "",
    ) -> str:
        now = time.monotonic()
        for value, ticket in list(self._waiting.items()):
            if ticket.expires_at < now:
                self._waiting.pop(value, None)
        value = secrets.token_urlsafe(32)
        self._waiting[value] = SocketTicket(
            path=unquote(path.partition("?")[0]),
            user_id=user.id if user is not None else None,
            admin_token=admin_token,
            device=device,
            page=page,
            login=login,
            expires_at=now + TICKET_SECONDS,
        )
        return value

    def redeem(
        self, value: str, path: str, device: PairedDevice | None = None
    ) -> SocketTicket | None:
        """Use up a ticket; None when it is unknown, too old or meant for another use."""
        ticket = self._waiting.pop(value, None)
        if ticket is None or ticket.path != path or ticket.device != device:
            return None
        return ticket if ticket.expires_at >= time.monotonic() else None


def ticket_of(scope: Scope) -> SocketTicket | None:
    """The ticket a connection was opened with."""
    return scope.get(TICKET_SCOPE_KEY)


def _take_ticket(scope: Scope) -> str:
    """Remove the ticket from the query, which is what an access log prints."""
    mark = f"{TICKET_PARAM}=".encode()
    parts = scope.get("query_string", b"").split(b"&")
    found = [part for part in parts if part.startswith(mark)]
    if found:
        scope["query_string"] = b"&".join(p for p in parts if p not in found)
    return found[0][len(mark) :].decode("latin-1") if found else ""


class SocketTicketMiddleware:
    """Log in a WebSocket that brings a ticket, before the login checks."""

    def __init__(self, app: ASGIApp, tickets: SocketTickets, user_scope_key: str):
        self._app = app
        self._tickets = tickets
        self._user_scope_key = user_scope_key

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        value = _take_ticket(scope) if scope["type"] == "websocket" else ""
        if value:
            ticket = self._tickets.redeem(
                value, scope.get("path", ""), device_of(scope)
            )
            user = None
            if ticket is not None and ticket.user_id is not None:
                user = await run_in_threadpool(_active_user, ticket.user_id)
                ticket = ticket if user is not None else None
            if ticket is None:
                reason = "socket ticket is not valid"
                await send({"type": "websocket.close", "code": 4401, "reason": reason})
                return
            scope[TICKET_SCOPE_KEY] = ticket
            scope[self._user_scope_key] = user
        await self._app(scope, receive, send)


def _active_user(user_id: int) -> User | None:
    with connection() as conn:
        user = get_user_by_id(conn, user_id)
    return user if user is not None and user.is_active else None


__all__ = [
    "TICKET_PARAM",
    "TICKET_SECONDS",
    "SocketTicket",
    "SocketTicketMiddleware",
    "SocketTickets",
    "ticket_of",
]
