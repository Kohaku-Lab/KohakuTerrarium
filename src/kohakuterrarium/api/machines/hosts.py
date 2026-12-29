"""Which node of this server a machine belongs to: that of its account."""

import asyncio
from typing import Any

from kohakuterrarium.api.auth.accounts.first_admin import COMMAND
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.nodes.scopes import AccountShutError
from kohakuterrarium.api.auth.nodes.worker_tokens import (
    NoOwnerError,
    UnknownTokenError,
    WorkerTokens,
)
from kohakuterrarium.api.deps import node_of
from kohakuterrarium.laboratory._internal.handshake import NotYetError
from kohakuterrarium.laboratory._internal.host import HostEngine


class Hosts:
    """Finds the running host for a machine, and starts its node if it has to."""

    def __init__(self, app_state: Any) -> None:
        self._app = app_state
        self._tokens = WorkerTokens(app_state)

    async def by_token(self, token: str) -> HostEngine | None:
        """The host of a pass code; None for one that nobody has.

        Raises :class:`NotYetError` while the server has no administrator.
        """
        try:
            user = await asyncio.to_thread(self._tokens.account_of, token)
        except NoOwnerError:
            raise NotYetError(f"no administrator yet: {COMMAND}") from None
        except UnknownTokenError:
            return None
        try:
            return await self._host_of(user)
        except AccountShutError:
            return None

    async def by_account(self, account: int | None) -> HostEngine:
        """The host of the account that let a paired machine in.

        Raises :class:`NotYetError` while that account is not there.
        """
        try:
            user = await asyncio.to_thread(self._tokens.account_of_pairing, account)
            return await self._host_of(user)
        except (LookupError, AccountShutError):
            raise NotYetError("the account it belongs to is not there now") from None

    async def _host_of(self, user: User | None) -> HostEngine:
        node = await asyncio.to_thread(node_of, self._app, user)
        return await node.open()


__all__ = ["Hosts"]
