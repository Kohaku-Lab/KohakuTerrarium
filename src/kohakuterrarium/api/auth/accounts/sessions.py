"""Validate, refresh, and delete browser sessions.

Session identifiers are high-entropy values rotated at login and stored verbatim so
request-time ``last_seen`` updates can address rows directly. Validation requires an
active user, a future expiry, which every use moves on, and optional idle-window
freshness.
"""

import sqlite3
from datetime import datetime, timedelta, timezone

from kohakuterrarium.api.auth.accounts.models import User, user_from_row
from kohakuterrarium.api.auth.unsaved_logins import unsaved_logins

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


def get_session_user(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    idle_minutes: int = 0,
) -> User | None:
    """Return the user only when the session and account remain active."""
    if not session_id:
        return None
    # Before the database: a login that is being saved is in both for a moment.
    if unsaved := unsaved_logins(conn).by_session(session_id):
        row = conn.execute(
            "SELECT id, username, role, is_active, created_at, last_login_at, kind, "
            "folders, ? AS expires_at, ? AS last_seen FROM users WHERE id = ?",
            (unsaved.expires_at, unsaved.last_seen, unsaved.user_id),
        ).fetchone()
    else:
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
    if unsaved := unsaved_logins(conn).by_session(session_id):
        unsaved.last_seen, unsaved.expires_at = _iso_now(), _iso_in(expire_hours)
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
    unsaved = unsaved_logins(conn).by_session(session_id)
    if unsaved is not None and unsaved.user_id == user_id:
        return unsaved.expires_at
    row = conn.execute(
        "SELECT expires_at FROM sessions WHERE session_id = ? AND user_id = ?",
        (session_id, user_id),
    ).fetchone()
    return row["expires_at"] if row else None


def delete_session(conn: sqlite3.Connection, session_id: str) -> bool:
    if not session_id:
        return False
    if unsaved_logins(conn).end(lambda one: one.session_id == session_id):
        return True
    cur = conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
    conn.commit()
    return cur.rowcount > 0


def delete_user_sessions(conn: sqlite3.Connection, user_id: int) -> int:
    """Invalidate every browser session owned by the user."""
    unsaved = unsaved_logins(conn).end(lambda one: one.user_id == user_id)
    cur = conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.commit()
    return cur.rowcount + unsaved


def session_ids_of(conn: sqlite3.Connection, user_id: int) -> list[str]:
    """The sessions of the user, also those that have run out."""
    unsaved = [one.session_id for one in unsaved_logins(conn).of(user_id)]
    rows = conn.execute("SELECT session_id FROM sessions WHERE user_id = ?", (user_id,))
    return unsaved + [row["session_id"] for row in rows]


def gc_expired(conn: sqlite3.Connection) -> int:
    """Remove every expired session row.  Returns the count deleted."""
    cur = conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (_iso_now(),))
    conn.commit()
    return cur.rowcount


__all__ = [
    "delete_session",
    "delete_user_sessions",
    "gc_expired",
    "get_session_user",
    "iso_last_use_due",
    "session_expiry",
    "session_ids_of",
    "touch_last_seen",
]
