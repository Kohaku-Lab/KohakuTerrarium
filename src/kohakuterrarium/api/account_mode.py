"""Whether people have accounts on this server, and what runs because of that.

Without accounts one node serves everybody; with accounts each has its own, the server
follows changes of them and ends idle node processes. When accounts are turned on or
off, all of that stops and starts again as at a start of the server, with the sessions,
Gems and Symbionts that ran. Connected machines join again by themselves.
"""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.api.auth.accounts.changes import account_changes, watch_accounts
from kohakuterrarium.api.auth.carry_over import carry_over
from kohakuterrarium.api.auth.nodes.idle import end_idle_nodes
from kohakuterrarium.api.auth.nodes.open_sockets import open_sockets
from kohakuterrarium.api.deps import (
    _session_dir,
    all_session_dirs,
    has_accounts,
    open_shared,
    stop_shared,
)
from kohakuterrarium.api.restore.boot import bring_everything, settle_rows, take_over
from kohakuterrarium.studio.identity.node_settings import load_settings, runs_separate
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.studio.sessions.live.auto_resume import auto_resume_enabled
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class AlreadySoError(Exception):
    """Accounts are on, or off, already."""


class AccountMode:
    """Starts and stops what depends on accounts, and turns them on or off."""

    def __init__(self, app: Any) -> None:
        self._app = app
        self._state = app.state
        self._changing = asyncio.Lock()
        self._following: list[asyncio.Task] = []
        self._switch: asyncio.Task | None = None

    async def open(self) -> None:
        """Have the creatures of a server without accounts run from now on.

        What its user or the first administrator left is brought to where it is used.
        """
        if not self._state.auth_config.only_here:
            await asyncio.to_thread(carry_over, self._state.auth_config)
        await asyncio.to_thread(settle_rows, self._app)
        if not has_accounts(self._state):
            await open_shared()

    async def follow(self) -> None:
        """Follow the accounts, if there are any, until :meth:`stop`."""
        if not has_accounts(self._state):
            return
        changes = account_changes(self._app)

        async def follow_accounts() -> None:
            await asyncio.to_thread(self._state.missing_admin.look)
            await asyncio.to_thread(carry_over, self._state.auth_config)
            await take_over(self._app, changes.take_back())
            for keeper in self._keepers:
                keeper.look()

        self._following.append(await watch_accounts(changes, follow_accounts))
        if runs_separate() and (minutes := load_settings().idle_minutes):
            idle = end_idle_nodes(self._state.scopes, minutes * 60)
            self._following.append(asyncio.create_task(idle))

    async def stop(self) -> None:
        """Follow the accounts no more, once a change under way has ended."""
        async with self._changing:
            await self._unfollow()

    async def turn(self, on: bool, save: Callable[[], T]) -> T:
        """Turn accounts on or off; returns what ``save`` does.

        ``save`` runs in a thread and changes the auth configuration of the server; when
        it raises, nothing has changed. The change ends also when nobody waits for it.
        """
        self._switch = asyncio.create_task(self._turn(on, save))
        return await asyncio.shield(self._switch)

    async def _turn(self, on: bool, save: Callable[[], T]) -> T:
        async with self._changing:
            if has_accounts(self._state) is on:
                raise AlreadySoError
            saved = await asyncio.to_thread(save)
            # Nobody gets to the nodes that stop from here on.
            open_sockets(self._app).end_all()
            await self._stop_everything(on)
            await self._start_everything()
            logger.info("accounts were turned on or off", on=on)
            return saved

    async def reopen(self, meanwhile: Callable[[], Any]) -> None:
        """Close the sessions of a server whose creatures run in it, and open them again.

        ``meanwhile`` runs in a thread while none is open.
        """
        self._switch = asyncio.create_task(self._reopen(meanwhile))
        await asyncio.shield(self._switch)

    async def _reopen(self, meanwhile: Callable[[], Any]) -> None:
        async with self._changing:
            open_sockets(self._app).end_all()
            await self._stop_everything(not has_accounts(self._state))
            await asyncio.to_thread(meanwhile)
            await self._start_everything()

    async def _stop_everything(self, on: bool) -> None:
        await _try("accounts", self._unfollow)
        for keeper in self._keepers:
            await _try("managers", keeper.stop)
        await _try("restore", self.end_restore)
        if on:
            await _try("node", stop_shared)
            left = [Path(_session_dir())]
        else:
            await _try("nodes of the accounts", self._state.scopes.evict_all_async)
            await self._state.scopes.all_stopped()
            left = all_session_dirs()
        for folder in left:
            await asyncio.to_thread(live_sessions().let_go, folder)

    async def _start_everything(self) -> None:
        await self.open()
        self._state.restore_outcomes = []
        restore = None
        if auto_resume_enabled():
            restore = asyncio.create_task(bring_everything(self._app))
        self._state.restore_task = restore
        await self.follow()
        for keeper in self._keepers:
            keeper.start(after=restore)

    async def end_restore(self) -> None:
        """Bring back no more sessions."""
        for name in ("restore_task", "away_task"):
            task = getattr(self._state, name, None)
            if task is not None:
                await _end(task)

    async def _unfollow(self) -> None:
        tasks, self._following = self._following, []
        for task in tasks:
            await _end(task)

    @property
    def _keepers(self) -> tuple[Any, ...]:
        return self._state.gem_keeper, self._state.symbiont_keeper


async def _end(task: asyncio.Task) -> None:
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def _try(name: str, stop: Callable[[], Awaitable[Any]]) -> None:
    """Stop one part; the others follow, whatever happens to it."""
    try:
        await stop()
    except Exception:
        logger.exception("a part of the server did not stop", part=name)


__all__ = ["AccountMode", "AlreadySoError"]
