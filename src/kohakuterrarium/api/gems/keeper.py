"""Keeps a :class:`GemHost` beside every engine whose account has a Gem.

An engine of an account can be replaced while the server runs. The keeper looks once
a minute, so its Gems go on in the new one, and those of a closed account stop.
"""

import asyncio
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from kohakuterrarium.api.account_folder import account_folder
from kohakuterrarium.api.auth.config import AuthConfig, load_auth_config
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.engine_pool import EnginePool, _user_session_dir
from kohakuterrarium.api.auth.host_paths import HostPaths, user_paths
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.users import get_user_by_id, list_users
from kohakuterrarium.api.deps import _session_dir, get_service_legacy
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.gems.record.folder import gems_folder, saved_gems
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.sessions.registry import get_session_meta
from kohakuterrarium.terrarium import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TEND_EVERY_S = 60
SHARED = ""


class GemKeeper:
    """All hosts of one server, by account; the empty name is a server without accounts."""

    def __init__(self, app: Any) -> None:
        self._app = app
        self._hosts: dict[str, GemHost] = {}
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None

    def start(self, after: asyncio.Task | None = None) -> None:
        """Let every Gem live, once ``after`` has restored the sessions."""
        self._task = asyncio.create_task(self._keep(after), name="gem_keeper")

    def has_gems(self) -> bool:
        """Whether a Gem lives here, so that somebody will need this server again."""
        return any(host.living() for host in list(self._hosts.values()))

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        async with self._lock:
            hosts, self._hosts = list(self._hosts.values()), {}
            for host in hosts:
                await host.stop()

    async def host(self, user: User | None) -> GemHost:
        """The host for the account of a request, started when it is needed."""
        isolated = self._isolated
        if isolated and user is None:
            raise HTTPException(401, "Log in: a Gem belongs to an account")
        async with self._lock:
            return await self._host_for(user if isolated else None)

    async def _keep(self, after: asyncio.Task | None) -> None:
        if after is not None:
            await asyncio.wait([after])
        while True:
            try:
                await self.tend()
            except Exception:  # noqa: BLE001 - the next look may do better
                logger.exception("Looking after the Gems failed")
            await asyncio.sleep(TEND_EVERY_S)

    async def tend(self) -> None:
        """Bring the hosts in step with the accounts and engines there are now."""
        if not self._isolated:
            accounts: list[User | None] = [None]
        else:
            accounts = await asyncio.to_thread(_active_users)
        async with self._lock:
            known = {_name(user) for user in accounts}
            for name in set(self._hosts) - known:
                await self._hosts.pop(name).stop()
            for user in accounts:
                root = gems_folder(self._folder(user))
                if _name(user) in self._hosts or await asyncio.to_thread(
                    saved_gems, root
                ):
                    await (await self._host_for(user)).tend()

    async def _host_for(self, user: User | None) -> GemHost:
        service = self._service(user)
        host = self._hosts.get(_name(user))
        if host is not None:
            if host.engine is service.engine:
                return host
            await host.stop()
        reach = await asyncio.to_thread(self._reach, user)
        host = self._hosts[_name(user)] = GemHost(service, reach)
        await host.start()
        return host

    @property
    def _isolated(self) -> bool:
        auth = getattr(self._app.state, "auth_config", None)
        if not isinstance(auth, AuthConfig):
            auth = load_auth_config()
        return auth.multi_user_enabled

    def _service(self, user: User | None) -> Any:
        if user is None:
            return get_service_legacy()
        pool: EnginePool = self._app.state.engine_pool
        engine = pool.get_or_create(
            user.id, is_admin=user.role == "admin", limited=user.limited
        )
        service = LocalTerrariumService(engine)
        service.set_runtime_graph_meta_lookup(partial(get_session_meta, service))
        return service

    def _folder(self, user: User | None) -> Path:
        return Path(_session_dir()) if user is None else _user_session_dir(user.id)

    def _reach(self, user: User | None) -> Reach:
        if user is None:
            return Reach(session_dir=self._folder(None))
        return Reach(
            session_dir=self._folder(user),
            owner=str(user.id),
            user_id=user.id,
            folder=str(account_folder(user.id) or ""),
            refuses=lambda path: self._paths_now(user.id).refuses(path),
        )

    def _paths_now(self, user_id: int) -> HostPaths:
        """What an account may name at present; its administrator can change it."""
        with connection() as conn:
            user = get_user_by_id(conn, user_id)
        if user is not None and user.role == "admin":
            return HostPaths(everything=True)
        return user_paths(self._app, user)


def _name(user: User | None) -> str:
    return SHARED if user is None else str(user.id)


def _active_users() -> list[User]:
    with connection() as conn:
        return [user for user in list_users(conn) if user.is_active]


__all__ = ["GemKeeper"]
