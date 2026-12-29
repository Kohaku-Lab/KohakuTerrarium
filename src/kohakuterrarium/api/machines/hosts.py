"""Which node of this server a machine belongs to: that of its account."""

import asyncio
from pathlib import Path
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
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.terrarium.multi_node.record import record_of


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

    def main_account(self) -> int | None:
        """The account whose the machines without one are. Requires blocking."""
        return self._tokens.main_account()

    async def names_of(self, account: int | None) -> dict[str, str]:
        """Every name that a machine of this account ever had here, with the id of that
        machine, empty where it is not known.

        Raises :class:`NotYetError` while that account is not there.
        """
        host = await self.by_account(account)
        user = await asyncio.to_thread(self._tokens.account_of_pairing, account)
        node = await asyncio.to_thread(node_of, self._app, user)
        # Those from before names were kept.
        listed = await asyncio.to_thread(_with_sessions, node.session_dir)
        older = listed | set(record_of(node.service).left) | host.alive_clients()
        known = {name: host.names.had_by(name) or "" for name in host.names.since()}
        return {**dict.fromkeys(older - {"", HOST_NODE_ID}, ""), **known}

    async def _host_of(self, user: User | None) -> HostEngine:
        node = await asyncio.to_thread(node_of, self._app, user)
        return await node.open()


def _with_sessions(folder: Path) -> set[str]:
    """The machines that a session of ``folder`` is of."""
    counts = get_session_index_default(folder).location_counts()
    return {str(node or "") for node, _pwd in counts}


__all__ = ["Hosts"]
