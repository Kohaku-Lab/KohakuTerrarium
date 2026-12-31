"""Keeps the managers of every account at work, on the node the account works in.

A node can be replaced while the server runs, and its process can start again. The
keeper looks once a minute, and at once when a process comes back, so that its
managers go on there; those of a closed account stop.
"""

import asyncio
import contextlib
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.first_admin import (
    active_users,
    earlier_session_dirs,
)
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import get_user_by_id
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import get_optional_user
from kohakuterrarium.api.auth.host_paths import HostPaths, user_paths
from kohakuterrarium.api.auth.nodes.scopes import AccountShutError, _user_session_dir
from kohakuterrarium.api.caller.account_folder import account_folder
from kohakuterrarium.api.deps import _session_dir, has_accounts, service_of
from kohakuterrarium.api.managers.facts import server_facts
from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.laboratory._internal.client import RequestAbortedError
from kohakuterrarium.studio.node.sessions.here import ask_here, directory_of
from kohakuterrarium.studio.node.sessions.news import tell_asked
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TEND_EVERY_S = 60
STOP_WITHIN_S = 20
SHARED = ""
# The node process is about to end, or has ended, and its managers with it.
_PROCESS_ENDS = (NodeStoppedError, NodeLostError, RequestAbortedError)


class AccountManagers:
    """Asks the managers of one kind of one account."""

    def __init__(self, keeper: "Keeper", user: User | None) -> None:
        self._keeper = keeper
        self._user = user

    async def ask(self, name: str, /, **args: Any) -> Any:
        """Run the operation ``name`` of their :class:`studio.manage.hosts.Hosts`."""
        return await self._keeper.ask(self._user, name, **args)

    def has_saved(self) -> bool:
        """Whether the account has any (requires blocking)."""
        return self._keeper._needed_by(self._user)

    def session_dirs(self) -> list[Path]:
        """Where the sessions of the account are, the present place first."""
        return self._keeper.session_dirs(self._user)


class Keeper:
    """The managers of one kind in a server, by account.

    The empty name is a server without accounts.
    """

    #: The kind whose operations are asked.
    KIND = ""
    #: What a caller without a login is told.
    WHOSE = "Log in: this belongs to an account"

    def __init__(self, app: Any) -> None:
        self._app = app
        # The service whose node was asked last, and how many managers are there.
        self._asked: dict[str, Any] = {}
        self._living: dict[str, int] = {}
        # What those of each account asked the user, and how their calls into rooms
        # stood, when they were last heard of.
        self._told: dict[str, list[list[Any]]] = {}
        self._task: asyncio.Task | None = None
        self._has_looked = False
        self._look = asyncio.Event()
        self._lock = asyncio.Lock()

    def _has_saved(self, session_dir: Path) -> bool:
        """Whether an account needs them before somebody asks (requires blocking)."""
        raise NotImplementedError

    def start(self, after: asyncio.Task | None = None) -> None:
        """Bring everyone in, once ``after`` has restored the sessions."""
        self._has_looked = False
        self._task = asyncio.create_task(self._keep(after), name=type(self).__name__)

    def has_any(self) -> bool:
        """Whether somebody is there who will need this server again."""
        return any(self._living.values())

    def may_have_any(self) -> bool:
        """The same, and true until the first look has told."""
        return not self._has_looked or self.has_any()

    def may_come(self) -> bool:
        """Whether some of them are not at work yet since the server, or a node, started."""
        return not self._has_looked

    def _look_again(self) -> None:
        """Look at once for those of a node process that has started."""
        self._has_looked = False
        self.look()

    def look(self) -> None:
        """Look at the accounts at once."""
        self._look.set()

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        async with self._lock:
            for name in list(self._asked):
                await self._part_from(name)

    def of(self, user: User | None) -> AccountManagers:
        """The managers for the account of a request."""
        return AccountManagers(self, self._account_of(user))

    def _account_of(self, user: User | None) -> User | None:
        """The account that ``user`` works in now, None in a server without accounts."""
        if not self._isolated:
            return None
        if user is None:
            raise HTTPException(401, self.WHOSE)
        return user

    async def ask(self, user: User | None, operation: str, /, **args: Any) -> Any:
        while True:
            user = self._account_of(user)
            name, service = _name(user), self._service(user)
            if self._asked.get(name) is not service:
                async with self._lock:
                    await self._move_to(name, service)
            account = await asyncio.to_thread(self._account, user, service)
            if self._asked.get(name) is service:
                break
            # Its managers ended meanwhile: accounts were turned on or off.
        found = await ask_here(
            service, f"{self.KIND}.{operation}", account=account, **args
        )
        self._living[name] = found["living"]
        told = [found["asks"], found["calls"]]
        if told != self._told.get(name, [[], []]):
            self._told[name] = told
            tell_asked(service)
        return found["answer"]

    async def _move_to(self, name: str, service: Any) -> None:
        if self._asked.get(name) is service:
            return
        await self._part_from(name)
        self._asked[name] = service
        if (directory := directory_of(service)) is not None:
            directory.on_start.append(self._look_again)

    async def _part_from(self, name: str, *, closed: bool = False) -> None:
        """Stop them on the node that was asked last.

        A node process that ends stops its own; it goes on when only the account is
        ``closed``.
        """
        self._living.pop(name, None)
        self._told.pop(name, None)
        service = self._asked.pop(name, None)
        if service is None or (directory_of(service) is not None and not closed):
            return
        try:
            await asyncio.wait_for(
                ask_here(service, f"{self.KIND}.stop"), STOP_WITHIN_S
            )
        except _PROCESS_ENDS:
            # They ended with it.
            return
        except Exception:  # noqa: BLE001 - the others stop all the same
            logger.exception("The managers of an account did not stop", kind=self.KIND)

    async def _keep(self, after: asyncio.Task | None) -> None:
        if after is not None:
            await asyncio.wait([after])
        while True:
            self._look.clear()
            try:
                await self.tend()
            except Exception:  # noqa: BLE001 - the next look may do better
                logger.exception("Looking after the managers failed", kind=self.KIND)
            self._has_looked = True
            try:
                await asyncio.wait_for(self._look.wait(), TEND_EVERY_S)
            except asyncio.TimeoutError:
                pass

    async def tend(self) -> None:
        """Bring the managers in step with the accounts and nodes there are now."""
        if not self._isolated:
            accounts: list[User | None] = [None]
        else:
            accounts = await asyncio.to_thread(active_users)
        known = {_name(user) for user in accounts}
        async with self._lock:
            for name in set(self._asked) - known:
                await self._part_from(name, closed=True)
        needed = [
            user for user in accounts if await asyncio.to_thread(self._needed_by, user)
        ]
        for user in needed:
            # Their node processes start side by side.
            with contextlib.suppress(AccountShutError):
                self._service(user)
        for user in needed:
            try:
                await self.ask(user, "tend")
            except AccountShutError:
                # It was shut since the accounts were read; the next look parts from it.
                continue
            except _PROCESS_ENDS:
                # There are some, and their process calls for a look when it is back.
                self._living.setdefault(_name(user), 1)
            except Exception:  # noqa: BLE001 - the others are looked after all the same
                if user is None and self._isolated:
                    # Accounts were turned on since they were read.
                    self.look()
                    return
                logger.exception(
                    "Looking after the managers failed",
                    kind=self.KIND,
                    account=_name(user),
                )

    @property
    def _isolated(self) -> bool:
        return has_accounts(self._app.state)

    def _service(self, user: User | None) -> Any:
        return service_of(self._app.state, user)

    def _folder(self, user: User | None) -> Path:
        return Path(_session_dir()) if user is None else _user_session_dir(user.id)

    def session_dirs(self, user: User | None) -> list[Path]:
        """Where the sessions of an account are, the present place first."""
        earlier = [] if user is None else earlier_session_dirs(user)
        return [self._folder(user), *earlier]

    def _needed_by(self, user: User | None) -> bool:
        return any(map(self._has_saved, self.session_dirs(user)))

    def _account(self, user: User | None, service: Any) -> dict[str, Any]:
        """What the operations have to know of an account."""
        if user is None:
            facts = server_facts(self._app, None, service)
            return {
                "session_dir": str(self._folder(None)),
                "folders": None,
                "server": facts,
                "own_server": self._own_server(facts),
            }
        with connection() as conn:
            now = get_user_by_id(conn, user.id)
        paths = self._paths_now(now)
        facts = server_facts(self._app, now, service)
        return {
            "server": facts,
            "own_server": self._own_server(facts),
            "session_dir": str(self._folder(user)),
            "earlier_dirs": [str(path) for path in earlier_session_dirs(now or user)],
            "owner": str(user.id),
            "user_id": user.id,
            "folder": str(account_folder(user.id) or ""),
            "folders": None if paths.everything else paths.scope.given,
        }

    def _own_server(self, facts: dict[str, Any]) -> dict[str, Any] | None:
        """How the server was started, for an account that sees the settings of the KT."""
        server = getattr(self._app.state, "at_login", None)
        return server.given if server is not None and facts["runs_host"] else None

    def _paths_now(self, user: User | None) -> HostPaths:
        """What an account may name at present; its administrator can change it."""
        if user is not None and user.role == "admin":
            return HostPaths(everything=True)
        return user_paths(self._app, user)


def _name(user: User | None) -> str:
    return SHARED if user is None else str(user.id)


async def managers_of(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> list[AccountManagers]:
    """Dependency: the managers of the caller's account, of every kind it has."""
    state = conn_info.app.state
    kept = (getattr(state, name, None) for name in ("gem_keeper", "symbiont_keeper"))
    keepers = [one for one in kept if one is not None]
    if user is None and any(one._isolated for one in keepers):
        return []
    found = [one.of(user) for one in keepers]
    return [one for one in found if await asyncio.to_thread(one.has_saved)]


__all__ = ["AccountManagers", "Keeper", "managers_of"]
