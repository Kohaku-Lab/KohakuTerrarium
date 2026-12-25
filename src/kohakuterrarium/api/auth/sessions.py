"""Create, validate, refresh, and delete browser sessions.

Session identifiers are high-entropy values rotated at login and stored verbatim so
request-time ``last_seen`` updates can address rows directly. Validation requires an
active user, a future expiry, which every use moves on, and optional idle-window
freshness.
"""

import sqlite3
from datetime import datetime, timedelta, timezone

from kohakuterrarium.api.auth.crypto import generate_session_id
from kohakuterrarium.api.auth.models import User, user_from_row

# A last use is written again only once the stored one is this old.
LAST_USE_SECONDS = 10


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def iso_last_use_due() -> str:
    """The time before which a stored last use is out of date."""
    due = datetime.now(timezone.utc) - timedelta(seconds=LAST_USE_SECONDS)
    return due.isoformat()


def _iso_in(hours: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _iso_minutes_ago(minutes: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def create_session(
    conn: sqlite3.Connection,
    user_id: int,
    *,
    expire_hours: int,
    user_agent: str | None = None,
    token_id: int | None = None,
) -> tuple[str, str]:
    """Insert a new session row; return ``(session_id, expires_at)``.

    ``token_id`` is the API token that the same login gave.
    """
    session_id = generate_session_id()
    expires_at = _iso_in(expire_hours)
    created_at = _iso_now()
    conn.execute(
        "INSERT INTO sessions(session_id, user_id, expires_at, "
        "created_at, user_agent, last_seen, token_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            session_id,
            user_id,
            expires_at,
            created_at,
            user_agent,
            created_at,
            token_id,
        ),
    )
    conn.commit()
    return session_id, expires_at


def get_session_user(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    idle_minutes: int = 0,
) -> User | None:
    """Return the user only when the session and account remain active."""
    if not session_id:
        return None
    row = conn.execute(
        """
        SELECT u.id, u.username, u.role, u.is_active,
               u.created_at, u.last_login_at, u.kind, u.folders,
               s.expires_at, s.last_seen
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.session_id = ?
        """,
        (session_id,),
    ).fetchone()
    if row is None:
        return None
    if not row["is_active"]:
        return None
    # Uniform UTC ISO-8601 timestamps preserve chronological order lexically.
    if row["expires_at"] <= _iso_now():
        return None
    # Zero disables idle expiry. New sessions seed ``last_seen``; a null value from
    # older or manually inserted rows remains active to preserve migration compatibility.
    if idle_minutes > 0:
        last_seen = row["last_seen"]
        if last_seen is not None and last_seen < _iso_minutes_ago(idle_minutes):
            return None
    return user_from_row(row)


def touch_last_seen(
    conn: sqlite3.Connection, session_id: str, *, expire_hours: int
) -> None:
    """Record a use when the last one is out of date, without failing authentication.

    The session then ends ``expire_hours`` from now.
    """
    if not session_id:
        return
    try:
        conn.execute(
            "UPDATE sessions SET last_seen = ?, expires_at = ? WHERE session_id = ? "
            "AND (last_seen IS NULL OR last_seen < ?)",
            (_iso_now(), _iso_in(expire_hours), session_id, iso_last_use_due()),
        )
        conn.commit()
    except sqlite3.Error:
        # Activity telemetry must not turn an otherwise valid request into an error.
        pass


def session_expiry(
    conn: sqlite3.Connection, session_id: str, user_id: int
) -> str | None:
    """When a session of ``user_id`` ends; None when it is not theirs."""
    row = conn.execute(
        "SELECT expires_at FROM sessions WHERE session_id = ? AND user_id = ?",
        (session_id, user_id),
    ).fetchone()
    return row["expires_at"] if row else None


def delete_session(conn: sqlite3.Connection, session_id: str) -> bool:
    if not session_id:
        return False
    cur = conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
    conn.commit()
    return cur.rowcount > 0


def delete_user_sessions(conn: sqlite3.Connection, user_id: int) -> int:
    """Invalidate every browser session owned by the user."""
    cur = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()
    return cur.rowcount


def gc_expired(conn: sqlite3.Connection) -> int:
    """Remove every expired session row.  Returns the count deleted."""
    cur = conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_iso_now(),))
    conn.commit()
    return cur.rowcount


__all__ = [
    "create_session",
    "delete_session",
    "delete_user_sessions",
    "gc_expired",
    "get_session_user",
    "iso_last_use_due",
    "session_expiry",
    "touch_last_seen",
]
