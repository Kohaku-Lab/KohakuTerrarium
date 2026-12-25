"""A login as the database keeps it, and those it cannot take because the disk is full.

They are as good as saved ones until the server stops, and are saved once there is room.
"""

import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from kohakuterrarium.api.auth.accounts.crypto import (
    generate_session_id,
    generate_token,
    hash_token,
)
from kohakuterrarium.utils.file.computer import disk_full
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The name of a token that a program got by logging in.
LOGIN_TOKEN = "auto:web-login"


@dataclass
class NewLogin:
    """The cookie session of one login; ``token_hash`` is of the token it gave as well."""

    session_id: str
    user_id: int
    created_at: str
    expires_at: str
    last_seen: str
    user_agent: str
    token_hash: str = ""


def new_login(
    user_id: int, user_agent: str, *, expire_hours: int, with_token: bool
) -> tuple[NewLogin, str]:
    """A login of now, and the token it gives, if it gives one."""
    bearer = generate_token() if with_token else ""
    now = datetime.now(timezone.utc)
    login = NewLogin(
        session_id=generate_session_id(),
        user_id=user_id,
        created_at=now.isoformat(),
        expires_at=(now + timedelta(hours=expire_hours)).isoformat(),
        last_seen=now.isoformat(),
        user_agent=user_agent,
        token_hash=hash_token(bearer) if bearer else "",
    )
    return login, bearer


def write_login(conn: sqlite3.Connection, login: NewLogin) -> None:
    """Save all of ``login``, or nothing."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        token_id = None
        if login.token_hash:
            token_id = conn.execute(
                "INSERT INTO api_tokens(user_id, token_hash, name, last_used_at, "
                "created_at, user_agent) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    login.user_id,
                    login.token_hash,
                    LOGIN_TOKEN,
                    login.last_seen,
                    login.created_at,
                    login.user_agent,
                ),
            ).lastrowid
        conn.execute(
            "INSERT INTO sessions(session_id, user_id, expires_at, created_at, "
            "user_agent, last_seen, token_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                login.session_id,
                login.user_id,
                login.expires_at,
                login.created_at,
                login.user_agent,
                login.last_seen,
                token_id,
            ),
        )
        conn.execute(
            "UPDATE users SET last_login_at = ? WHERE id = ?",
            (login.created_at, login.user_id),
        )
        conn.execute("COMMIT")
    except sqlite3.Error:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


class UnsavedLogins:
    """The logins of one database that wait for room on its disk."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._logins: list[NewLogin] = []

    def __len__(self) -> int:
        return len(self._logins)

    def keep(self, login: NewLogin) -> None:
        with self._lock:
            self._logins.append(login)

    def of(self, user_id: int) -> list[NewLogin]:
        with self._lock:
            return [one for one in self._logins if one.user_id == user_id]

    def by_session(self, session_id: str) -> NewLogin | None:
        return self._first(lambda one: one.session_id == session_id)

    def by_token(self, token_hash: str) -> NewLogin | None:
        return self._first(lambda one: one.token_hash == token_hash)

    def _first(self, fits: Callable[[NewLogin], bool]) -> NewLogin | None:
        with self._lock:
            return next(filter(fits, self._logins), None)

    def end(self, fits: Callable[[NewLogin], bool]) -> int:
        """End every login that ``fits``; how many."""
        with self._lock:
            before = len(self._logins)
            self._logins = [one for one in self._logins if not fits(one)]
            return before - len(self._logins)

    def save(self, conn: sqlite3.Connection) -> None:
        """Save what there is room for."""
        with self._lock:
            while self._logins:
                try:
                    write_login(conn, self._logins[0])
                except sqlite3.IntegrityError as exc:
                    if disk_full(exc) is not None:
                        return
                    logger.info("A login of a deleted account was not saved")
                except sqlite3.Error:
                    return
                del self._logins[0]


_of_database: dict[str, UnsavedLogins] = {}


def unsaved_logins(conn: sqlite3.Connection) -> UnsavedLogins:
    """Those of the database that ``conn`` has open."""
    path = getattr(conn, "stands_for", "")
    path = path or conn.execute("PRAGMA database_list").fetchone()[2]
    return _of_database.setdefault(path, UnsavedLogins())


__all__ = [
    "LOGIN_TOKEN",
    "NewLogin",
    "UnsavedLogins",
    "new_login",
    "unsaved_logins",
    "write_login",
]
