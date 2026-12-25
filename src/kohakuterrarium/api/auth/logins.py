"""Where an account is logged in: browsers, other programs, and API tokens.

A row never holds the secret of a login: a browser is named by a hash of its session.
"""

import hashlib
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

from kohakuterrarium.api.auth.crypto import hash_token
from kohakuterrarium.api.remote_access.pairing.agent import device_name

# The name of a token that a program got by logging in.
LOGIN_TOKEN = "auto:web-login"

Kind = Literal["browser", "program", "token"]


@dataclass(frozen=True)
class Login:
    """One way into an account: a ``browser``, a ``program`` that logged in, or a ``token``.

    ``name`` is the device of the first two, as far as it is known, and what the user
    called a token. ``this`` marks the one that asks.
    """

    id: str
    kind: Kind
    name: str
    created_at: str
    last_used_at: str | None
    this: bool = False

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class Asking:
    """What a request proves itself with: the session of a cookie, and a token."""

    session_id: str = ""
    token: str = ""

    @property
    def login(self) -> str:
        """The same for everything that one login asks for; empty without one."""
        proof = self.session_id or self.token
        return hashlib.sha256(proof.encode()).hexdigest() if proof else ""


def _browser_id(session_id: str) -> str:
    return f"browser-{hashlib.sha256(session_id.encode()).hexdigest()[:24]}"


def _token_id(row_id: int) -> str:
    return f"token-{row_id}"


def list_logins(
    conn: sqlite3.Connection, user_id: int, asking: Asking, *, idle_minutes: int = 0
) -> list[Login]:
    """Every way into the account that still works, the last used first."""
    now = datetime.now(timezone.utc)
    sessions = conn.execute(
        "SELECT session_id, created_at, last_seen, user_agent, token_id FROM sessions "
        "WHERE user_id = ? AND expires_at > ?",
        (user_id, now.isoformat()),
    ).fetchall()
    if idle_minutes > 0:
        oldest = (now - timedelta(minutes=idle_minutes)).isoformat()
        sessions = [row for row in sessions if (row["last_seen"] or oldest) >= oldest]
    tokens = conn.execute(
        "SELECT id, name, created_at, last_used_at, user_agent, token_hash "
        "FROM api_tokens WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    known = {row["id"] for row in tokens}
    here = _asking_id(sessions, tokens, asking)
    found = [
        _browser(row, here) for row in sessions if row["token_id"] not in known
    ] + [_token(row, here) for row in tokens]
    return sorted(
        found, key=lambda one: one.last_used_at or one.created_at, reverse=True
    )


def _asking_id(
    sessions: list[sqlite3.Row], tokens: list[sqlite3.Row], asking: Asking
) -> str:
    """The id of the login that asks; its cookie counts before its token."""
    known = {row["id"] for row in tokens}
    for row in sessions:
        if asking.session_id and row["session_id"] == asking.session_id:
            both = row["token_id"] in known
            return (
                _token_id(row["token_id"]) if both else _browser_id(asking.session_id)
            )
    digest = hash_token(asking.token) if asking.token else ""
    return next((_token_id(r["id"]) for r in tokens if r["token_hash"] == digest), "")


def _browser(row: sqlite3.Row, here: str) -> Login:
    login_id = _browser_id(row["session_id"])
    name = device_name(row["user_agent"] or "")
    seen = row["last_seen"]
    return Login(login_id, "browser", name, row["created_at"], seen, login_id == here)


def _token(row: sqlite3.Row, here: str) -> Login:
    login_id, by_login = _token_id(row["id"]), row["name"] == LOGIN_TOKEN
    return Login(
        login_id,
        "program" if by_login else "token",
        device_name(row["user_agent"] or "") if by_login else row["name"],
        row["created_at"],
        row["last_used_at"],
        login_id == here,
    )


def end_login(conn: sqlite3.Connection, user_id: int, login_id: str) -> bool:
    """End one login of the account; False when it has none with this id."""
    kind, _, rest = login_id.partition("-")
    if kind == "token" and rest.isdecimal():
        token_id = int(rest)
        conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_id = ?",
            (user_id, token_id),
        )
        ended = conn.execute(
            "DELETE FROM api_tokens WHERE user_id = ? AND id = ?", (user_id, token_id)
        ).rowcount
        conn.commit()
        return ended > 0
    rows = conn.execute(
        "SELECT session_id FROM sessions WHERE user_id = ?", (user_id,)
    ).fetchall()
    ids = [row[0] for row in rows if _browser_id(row[0]) == login_id]
    conn.executemany("DELETE FROM sessions WHERE session_id = ?", [(i,) for i in ids])
    conn.commit()
    return bool(ids)


def end_other_browsers(conn: sqlite3.Connection, user_id: int, asking: Asking) -> int:
    """End every browser login of the account but the one that asks; how many."""
    others = "FROM sessions WHERE user_id = ? AND session_id != ?"
    who = (user_id, asking.session_id)
    # The session of a program goes too, but its token still gets in.
    [ended] = conn.execute(
        f"SELECT COUNT(*) {others} AND (token_id IS NULL "
        "OR token_id NOT IN (SELECT id FROM api_tokens))",
        who,
    ).fetchone()
    conn.execute(f"DELETE {others}", who)
    conn.commit()
    return ended


def end_program(conn: sqlite3.Connection, token: str) -> bool:
    """End the login that gave ``token``; False for a token the user made themselves."""
    row = conn.execute(
        "SELECT id, user_id FROM api_tokens WHERE token_hash = ? AND name = ?",
        (hash_token(token), LOGIN_TOKEN),
    ).fetchone()
    return row is not None and end_login(conn, row["user_id"], _token_id(row["id"]))


__all__ = [
    "Asking",
    "LOGIN_TOKEN",
    "Login",
    "end_login",
    "end_other_browsers",
    "end_program",
    "list_logins",
]
