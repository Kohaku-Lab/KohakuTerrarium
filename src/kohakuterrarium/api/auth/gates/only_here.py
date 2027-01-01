"""Answer this computer alone while nobody knows who may come in.

That is so when ``config.toml`` is there, cannot be read, and never was: see
:mod:`kohakuterrarium.api.auth.config_read`.
"""

import asyncio
import time
from contextlib import suppress
from typing import Any

from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.account_mode import AlreadySoError
from kohakuterrarium.api.auth.config import load_auth_config
from kohakuterrarium.api.auth.gates.caller import came_another_way
from kohakuterrarium.api.auth.gates.entrance_mark import device_of
from kohakuterrarium.api.auth.gates.public_requests import refusal

_UNGATED_PATHS = frozenset({"/healthz", "/readyz"})
_LOOK_EVERY_S = 1.0
REFUSAL = (
    "The settings of this KohakuTerrarium that say who may come in cannot be read, so it "
    "answers only the computer it runs on. Correct config.toml there ({fault}), then it "
    "answers again."
)


class OnlyHere:
    """Whether only this computer is answered, and the end of that once the file is whole.

    ``state`` is the application's, which holds the login settings in force.
    """

    def __init__(self, state: Any) -> None:
        self._state = state
        self._looking = asyncio.Lock()
        self._looked_at = float("-inf")

    @property
    def fault(self) -> str:
        return self._state.auth_config.unread

    async def holds(self) -> bool:
        """Whether it is so now; looks at the file again once a second at most."""
        if not self._state.auth_config.only_here:
            return False
        async with self._looking:
            if time.monotonic() - self._looked_at >= _LOOK_EVERY_S:
                await self._look()
                self._looked_at = time.monotonic()
        return self._state.auth_config.only_here

    async def _look(self) -> None:
        config = await asyncio.to_thread(load_auth_config)
        if config.only_here:
            return

        def take() -> None:
            self._state.auth_config = config

        if config.multi_user_enabled == self._state.auth_config.multi_user_enabled:
            take()
            return
        with suppress(AlreadySoError):
            await self._state.account_mode.turn(config.multi_user_enabled, take)


class OnlyHereMiddleware:
    """Refuse what comes from elsewhere while :class:`OnlyHere` holds."""

    def __init__(self, app: ASGIApp, only_here: OnlyHere):
        self._app = app
        self._only_here = only_here

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] in ("http", "websocket")
            and scope.get("path") not in _UNGATED_PATHS
            and _from_elsewhere(scope)
            and await self._only_here.holds()
        ):
            said = REFUSAL.format(fault=self._only_here.fault)
            await refusal(scope, "settings_unread", said, 503)(scope, receive, send)
            return
        await self._app(scope, receive, send)


def _from_elsewhere(scope: Scope) -> bool:
    return device_of(scope) is not None or came_another_way(HTTPConnection(scope))


__all__ = ["OnlyHere", "OnlyHereMiddleware"]
