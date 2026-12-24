"""Let a running server follow changes of its accounts, also those of ``kt admin``.

``kt admin`` is another process and only writes the account database.
"""

import asyncio
import sqlite3
import threading
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import replace
from typing import Any

from kohakuterrarium.api.auth.db import open_connection
from kohakuterrarium.api.auth.scopes import Scopes
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.open_sockets import open_sockets
from kohakuterrarium.api.auth.users import list_users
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

    def apply(self, user_id: int, user: User | None) -> None:
        """Follow the account as it is now; ``None`` was deleted."""
        with self._lock:
            self._apply(user_id, user)

    def learn(self, users: Iterable[User]) -> None:
        """Take the accounts as they are, without following anything."""
        with self._lock:
            self._known = {user.id: _rights(user) for user in users}

    def compare(self, conn: sqlite3.Connection) -> bool:
        """Follow every account that differs from what is known; whether one does."""
        with self._lock:
            before = self._known
            now = {user.id: user for user in list_users(conn)}
            for user_id, known in list(before.items()):
                user = now.get(user_id)
                if user is None or _rights(user) != known:
                    logger.info("an account was changed", user_id=user_id)
                    self._apply(user_id, user)
            self._known = {user.id: _rights(user) for user in now.values()}
            return self._known != before

    def _apply(self, user_id: int, user: User | None) -> None:
        if user is None:
            self._known.pop(user_id, None)
        else:
            self._known[user_id] = _rights(user)
            scopes: Scopes | None = getattr(self._app.state, "scopes", None)
            if scopes is not None and scopes.peek(user_id) is not None:
                scopes.get_or_create(
                    user_id, is_admin=user.role == "admin", limited=user.limited
                )
        open_sockets(self._app).end(user_id)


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
        """Follow what changed since the last look; whether an account did."""
        with self._lock:
            if self._conn is None:
                return False
            version = self._version()
            if version == self._seen:
                return False
            changed = self._changes.compare(self._conn)
            self._seen = version
            return changed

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
    return asyncio.create_task(_keep_looking(watch, then))


async def _keep_looking(watch: _Watch, then: Callable[[], Awaitable[None]]) -> None:
    try:
        while True:
            await asyncio.sleep(LOOK_SECONDS)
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
