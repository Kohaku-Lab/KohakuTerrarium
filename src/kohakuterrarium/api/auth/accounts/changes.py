"""Let a running server follow changes of its accounts, also those of ``kt admin``.

``kt admin`` is another process and only writes the account database.
"""

import asyncio
import contextlib
import sqlite3
import threading
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from typing import Any

from kohakuterrarium.api.auth.db import open_connection
from kohakuterrarium.api.auth.nodes.scopes import AccountShutError, Scopes
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.nodes.open_sockets import open_sockets
from kohakuterrarium.api.auth.unsaved_logins import unsaved_logins
from kohakuterrarium.api.auth.accounts.users import list_users
from kohakuterrarium.utils.platform.disk_room import StillConnection
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LOOK_SECONDS = 2.0


def _rights(user: User) -> User:
    """``user`` without what changes at every login."""
    return replace(user, last_login_at=None)


class AccountChanges:
    """Applies a change of an account to its running creatures and open sockets."""

    def __init__(self, app: Any) -> None:
        self._app = app
        self._lock = threading.Lock()
        self._known: dict[int, User] = {}
        # Accounts that were active again since somebody asked.
        self._back: set[int] = set()
        # Whether one was followed since the last comparison.
        self._followed = False
        # Ends the pause of the watcher; there is one while a server runs.
        self.look_soon: Callable[[], None] = lambda: None

    def apply(self, user_id: int, user: User | None) -> None:
        """Follow the account as it is now; ``None`` was deleted."""
        with self._lock:
            self._apply(user_id, user)

    def learn(self, users: Iterable[User]) -> None:
        """Take the accounts as they are, without following anything."""
        with self._lock:
            self._known = {user.id: _rights(user) for user in users}

    def take_back(self) -> set[int]:
        """The accounts that are active again since the last time this was asked."""
        with self._lock:
            back, self._back = self._back, set()
            return back

    def compare(self, conn: sqlite3.Connection) -> bool:
        """Follow every account that differs from what is known.

        Says whether there is a new one or one was followed since the last time.
        """
        with self._lock:
            now = {user.id: user for user in list_users(conn)}
            changed = not now.keys() <= self._known.keys()
            for user_id, known in list(self._known.items()):
                user = now.get(user_id)
                if user is None or _rights(user) != known:
                    logger.info("an account was changed", user_id=user_id)
                    self._apply(user_id, user)
            self._known = {user.id: _rights(user) for user in now.values()}
            changed, self._followed = changed or self._followed, False
            return changed

    def _apply(self, user_id: int, user: User | None) -> None:
        self._followed = True
        scopes: Scopes | None = getattr(self._app.state, "scopes", None)
        before = self._known.pop(user_id, None)
        if user is not None:
            self._known[user_id] = _rights(user)
            if user.is_active and before is not None and not before.is_active:
                self._back.add(user_id)
        if scopes is not None:
            if user is None or not user.is_active:
                # Nobody is left who could stop its creatures.
                scopes.evict(user_id)
                self._back.discard(user_id)
            elif scopes.peek(user_id) is not None:
                # One that was shut meanwhile is followed next.
                with contextlib.suppress(AccountShutError):
                    scopes.get_or_create(
                        user_id, is_admin=user.role == "admin", limited=user.limited
                    )
        open_sockets(self._app).end(user_id)
        remote = getattr(self._app.state, "remote_access", None)
        if user is None and remote is not None:
            if before is not None:
                remote.devices.remove_owner(before.username)
            remote.machines.paired.store.remove_account(user_id)


class _Watch:
    """The own connection that sees what others commit; one thread uses it at a time."""

    def __init__(self, changes: AccountChanges) -> None:
        self._changes = changes
        self._lock = threading.Lock()
        self._conn: sqlite3.Connection | None = open_connection()
        self._seen = self._version()
        changes.learn(list_users(self._conn))

    def _version(self) -> int:
        """SQLite's counter of the commits other connections made."""
        return self._conn.execute("PRAGMA data_version").fetchone()[0]

    def look(self) -> bool:
        """Follow what changed since the last look; whether an account did.

        Saves the logins that waited for room on the disk.
        """
        with self._lock:
            if self._conn is None:
                return False
            if isinstance(self._conn, StillConnection):
                self._open_again()
            if unsaved := unsaved_logins(self._conn):
                unsaved.save(self._conn)
            version = self._version()
            if version == self._seen:
                return False
            changed = self._changes.compare(self._conn)
            self._seen = version
            return changed

    def _open_again(self) -> None:
        """Take a connection that sees changes, once the disk has room for one."""
        fresh = open_connection()
        if isinstance(fresh, StillConnection):
            fresh.close()
            return
        self._conn.close()
        self._conn, self._seen = fresh, None

    def close(self) -> None:
        """Close the connection once a look under way has ended."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None


async def watch_accounts(
    changes: AccountChanges, then: Callable[[], Awaitable[None]]
) -> asyncio.Task:
    """Learn the accounts, then look for changes until the task is cancelled.

    ``then`` runs after every look that found a changed or a new one.
    """
    watch = await asyncio.to_thread(_Watch, changes)
    soon, loop = asyncio.Event(), asyncio.get_running_loop()
    changes.look_soon = lambda: loop.call_soon_threadsafe(soon.set)
    return asyncio.create_task(_keep_looking(watch, then, soon))


async def _keep_looking(
    watch: _Watch, then: Callable[[], Awaitable[None]], soon: asyncio.Event
) -> None:
    try:
        while True:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(soon.wait(), LOOK_SECONDS)
            soon.clear()
            try:
                if await asyncio.to_thread(watch.look):
                    await then()
            except Exception:  # noqa: BLE001 - the next look may succeed
                logger.warning("could not look for account changes", exc_info=True)
    finally:
        await asyncio.to_thread(watch.close)


def account_changes(app: Any) -> AccountChanges:
    """The :class:`AccountChanges` of ``app``."""
    found = getattr(app.state, "account_changes", None)
    if found is None:
        found = app.state.account_changes = AccountChanges(app)
    return found


__all__ = ["AccountChanges", "account_changes", "watch_accounts"]
