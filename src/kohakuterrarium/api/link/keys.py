"""Invitations and keys of agents outside KT; only their hashes are stored."""

import re
import secrets
import sqlite3
import time
import uuid
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.api.auth.accounts.crypto import generate_token, hash_token
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.private import ensure_private_file

#: An invitation that nobody used by then is void.
INVITATION_LASTS = 600.0
# No characters that look alike: a person may have to type a code.
_LETTERS = "abcdefghjkmnpqrstuvwxyz"
_CODE_LETTERS = _LETTERS + "23456789"

_GUEST_ID = re.compile(r"guest_[0-9a-f]{12}")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    guest_id     TEXT PRIMARY KEY,
    secret_hash  TEXT NOT NULL UNIQUE,
    name         TEXT NOT NULL DEFAULT '',
    privileged   INTEGER NOT NULL,
    graph_id     TEXT NOT NULL,
    session_name TEXT NOT NULL,
    user_id      INTEGER,
    expires_at   REAL
)
"""


@dataclass(frozen=True)
class Link:
    """One invitation (``expires_at`` set) or the key a guest got for it."""

    guest_id: str
    name: str
    privileged: bool
    graph_id: str
    session_name: str
    user_id: int | None
    expires_at: float | None

    @property
    def is_invitation(self) -> bool:
        return self.expires_at is not None

    @property
    def whole_kt(self) -> bool:
        """Whether it leads to all of KT and not into one session."""
        return not self.graph_id


def _plain(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch in _CODE_LETTERS)


def links_path() -> Path:
    return config_dir() / "link.db"


class LinkKeys:
    """The stored links of one KT installation. Every method blocks on disk."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or links_path()

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        ensure_private_file(self._path)
        conn = sqlite3.connect(self._path, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute(_SCHEMA)
            yield conn
        finally:
            conn.close()

    def invite(
        self,
        *,
        graph_id: str = "",
        session_name: str = "",
        privileged: bool,
        user_id: int | None = None,
    ) -> tuple[str, Link]:
        """Create an invitation; returns its one-time code, shown only now.

        Without a graph it is one to the whole KT.
        """
        # A letter first: Codex on Windows refuses a bare word that starts with a digit.
        rest = (secrets.choice(_CODE_LETTERS) for _ in range(15))
        letters = secrets.choice(_LETTERS) + "".join(rest)
        link = Link(
            guest_id=f"guest_{uuid.uuid4().hex[:12]}",
            name="",
            privileged=privileged,
            graph_id=graph_id,
            session_name=session_name,
            user_id=user_id,
            expires_at=time.time() + INVITATION_LASTS,
        )
        with self._open() as conn:
            conn.execute("DELETE FROM links WHERE expires_at < ?", (time.time(),))
            conn.execute(
                "INSERT INTO links VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    link.guest_id,
                    hash_token(letters),
                    link.name,
                    privileged,
                    graph_id,
                    session_name,
                    user_id,
                    link.expires_at,
                ),
            )
        return "-".join(letters[i : i + 4] for i in range(0, 16, 4)), link

    def accept(self, code: str) -> tuple[str, Link] | None:
        """Turn an unused invitation into a key, once; None when it is not valid."""
        key = generate_token()
        with self._open() as conn:
            row = conn.execute(
                "SELECT * FROM links WHERE secret_hash = ? AND expires_at > ?",
                (hash_token(_plain(code)), time.time()),
            ).fetchone()
            if row is None:
                return None
            taken = conn.execute(
                "UPDATE links SET secret_hash = ?, expires_at = NULL "
                "WHERE guest_id = ? AND expires_at IS NOT NULL",
                (hash_token(key), row["guest_id"]),
            )
            return (key, _link(row)) if taken.rowcount else None

    def give_back(self, code: str, link: Link) -> None:
        """Make an accepted invitation usable again after joining failed."""
        with self._open() as conn:
            conn.execute(
                "UPDATE links SET secret_hash = ?, expires_at = ? WHERE guest_id = ?",
                (hash_token(_plain(code)), link.expires_at, link.guest_id),
            )

    def find(self, key: str) -> Link | None:
        """The guest who holds ``key``."""
        with self._open() as conn:
            row = conn.execute(
                "SELECT * FROM links WHERE secret_hash = ? AND expires_at IS NULL",
                (hash_token(key),),
            ).fetchone()
        return _link(row) if row is not None else None

    def seated(
        self, guest_id: str, *, name: str, graph_id: str, session_name: str
    ) -> None:
        """Remember where a guest sits and what it is called there."""
        with self._open() as conn:
            conn.execute(
                "UPDATE links SET name = ?, graph_id = ?, session_name = ? "
                "WHERE guest_id = ?",
                (name, graph_id, session_name, guest_id),
            )

    def forget(self, *guest_ids: str) -> None:
        with self._open() as conn:
            conn.executemany(
                "DELETE FROM links WHERE guest_id = ?", [(one,) for one in guest_ids]
            )

    def is_gone(self, guest_id: str) -> bool:
        """Whether ``guest_id`` is one of a guest, and nobody holds it now."""
        if not _GUEST_ID.fullmatch(guest_id):
            return False
        with self._open() as conn:
            held = conn.execute(
                "SELECT 1 FROM links WHERE guest_id = ? "
                "AND (expires_at IS NULL OR expires_at > ?)",
                (guest_id, time.time()),
            ).fetchone()
        return held is None

    def of_whole_kt(self, owners: Collection[int | None] = (None,)) -> list[Link]:
        """Who manages the whole KT of ``owners``, and the invitations still open."""
        return self._of(owners, "graph_id = ''")

    def of_session(
        self,
        graph_id: str,
        session_name: str,
        owners: Collection[int | None] = (None,),
        known: Collection[str] = (),
    ) -> list[Link]:
        """The guests ``owners`` have in a session and the invitations still open.

        ``known`` are guests that the session itself names; a merge gave it another name.
        """
        marks = ", ".join("?" * len(known))
        of_it = (
            "(graph_id = ? OR (session_name != '' AND session_name = ?) "
            f"OR guest_id IN ({marks}))"
        )
        return self._of(owners, of_it, graph_id, session_name, *known)

    def _of(
        self, owners: Collection[int | None], where: str, *values: str
    ) -> list[Link]:
        with self._open() as conn:
            rows = conn.execute(
                f"SELECT * FROM links WHERE {where} "
                "AND (expires_at IS NULL OR expires_at > ?) ORDER BY rowid",
                (*values, time.time()),
            ).fetchall()
        return [_link(row) for row in rows if row["user_id"] in owners]


def _link(row: sqlite3.Row) -> Link:
    fields = {name: row[name] for name in Link.__dataclass_fields__}
    return Link(**{**fields, "privileged": bool(row["privileged"])})
