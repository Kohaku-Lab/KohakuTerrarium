"""What the user allowed for one session: no copy that somebody else gets has it."""

import sqlite3

from kohakuterrarium.session.vault.io import key_text

# Ends the key of the calls of a creature that a yes to its question lets run once.
GRANTED = ":granted"
# Begins the keys of the tools that are not asked about in this session.
_ALWAYS = "plugin:permgate:"


def forget_allowed(db: sqlite3.Connection) -> None:
    """Take every yes of the user out of a session file; requires blocking."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'state'").fetchone():
        return
    keys = [key for (key,) in db.execute("SELECT key FROM state") if _is_yes(key)]
    db.executemany("DELETE FROM state WHERE key = ?", [(key,) for key in keys])


def _is_yes(key: bytes | str) -> bool:
    name = key_text(key)
    return name.startswith(_ALWAYS) or name.endswith(GRANTED)


__all__ = ["GRANTED", "forget_allowed"]
