"""The first administrator: how a server gets one, and what is theirs.

The first active administrator has what KT worked on before there were accounts: the
Gems and Symbionts, the workers with the main token and, where every caller needs an
account, the sessions. Their files stay in the shared folders.
"""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import list_users
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection, ensure_migrated
from kohakuterrarium.api.auth.namespace import shared_session_dir
from kohakuterrarium.utils.config_dir import with_home

#: Makes an administrator on the computer that runs the server.
COMMAND = "kt admin users add NAME --role admin"


def active_users() -> list[User]:
    """Every account that may log in (requires blocking)."""
    with connection() as conn:
        return [user for user in list_users(conn) if user.is_active]


def limited_accounts(config: AuthConfig) -> int:
    """How many accounts that may log in are limited to folders (requires blocking)."""
    if not config.multi_user_enabled:
        return 0
    ensure_migrated()
    return sum(user.limited for user in active_users())


def first_admin(users: list[User] | None = None) -> User | None:
    """The active administrator with the oldest account, of ``users`` or of all."""
    found = active_users() if users is None else users
    admins = [user for user in found if user.role == "admin"]
    return min(admins, key=lambda user: user.id, default=None)


def has_admin(conn: sqlite3.Connection) -> bool:
    """Whether there is an administrator, active or not."""
    row = conn.execute("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1").fetchone()
    return row is not None


def needs_admin(config: AuthConfig) -> bool:
    """Whether accounts are on and nobody can manage them (requires blocking)."""
    if not config.multi_user_enabled:
        return False
    ensure_migrated()
    with connection() as conn:
        return not has_admin(conn)


class MissingAdmin:
    """Says on a running server that it has no administrator, as long as that is so."""

    def __init__(self, state: Any) -> None:
        self._state = state
        #: Called once there is one.
        self.when_made: list[Callable[[], None]] = []

    def command(self) -> str:
        """How to make one here; empty when none is missing (requires blocking)."""
        return with_home(COMMAND) if needs_admin(self._state.auth_config) else ""

    def look(self) -> None:
        """Look again whether there is one now (requires blocking)."""
        if self.when_made and not self.command():
            made, self.when_made = self.when_made, []
            for tell in made:
                tell()


def owned_ids(config: AuthConfig, user: User | None) -> tuple[int | None, ...]:
    """Under which account ids things of ``user`` are kept; ``None`` is no account."""
    if user is None:
        return (None,)
    if config.multi_user_enabled and _is_first(user):
        return user.id, None
    return (user.id,)


def earlier_session_dirs(user: User) -> list[Path]:
    """The session folders from before there were accounts, if they are of ``user``."""
    return [shared_session_dir()] if _is_first(user) else []


def _is_first(user: User) -> bool:
    first = first_admin()
    return first is not None and first.id == user.id


__all__ = [
    "COMMAND",
    "MissingAdmin",
    "active_users",
    "earlier_session_dirs",
    "first_admin",
    "has_admin",
    "limited_accounts",
    "needs_admin",
    "owned_ids",
]
