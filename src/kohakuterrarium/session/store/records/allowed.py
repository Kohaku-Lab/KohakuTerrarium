"""What the user allowed for one session: no copy that somebody else gets has it."""

import json
import sqlite3
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store.records.plugin_state import PLUGIN_STATE_PREFIX
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.session.vault.io import key_text
from kohakuterrarium.session.vault.library import KVault

# Ends the key of the calls of a creature that a yes to its question lets run once.
GRANTED = ":granted"
GATE = "permgate"
# Begins the keys of the tools that are not asked about in this session.
_ALWAYS = f"plugin:{GATE}:"
ALLOWED, DECIDED = f"{_ALWAYS}allowed", f"{_ALWAYS}decided"
# Those that a session from elsewhere brought and the user did not allow here.
HELD = f"{_ALWAYS}held"
OWN_WORD = "own_word"
FREE = "free"


def forget_allowed(path: Path, db: sqlite3.Connection) -> None:
    """Take every yes of the user out of the session file ``path``, open as ``db``.

    A creature that was to go ahead does as Settings says again; requires blocking.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'state'").fetchone():
        return
    keys = [key for (key,) in db.execute("SELECT key FROM state")]
    if free := [name for name in map(_whose_word, keys) if name]:
        _gate_again(path, free)
    db.executemany(
        "DELETE FROM state WHERE key = ?", [(key,) for key in keys if _is_yes(key)]
    )


def word_row(creature: str) -> str:
    """The key of what the user chose for ``creature`` alone: to ask, or go ahead."""
    word = json.dumps([creature, GATE, OWN_WORD], separators=(",", ":"))
    return f"{PLUGIN_STATE_PREFIX}{word}"


def _is_yes(key: bytes | str) -> bool:
    name = key_text(key)
    return name.startswith(_ALWAYS) or name.endswith(GRANTED) or bool(_whose_word(key))


def _whose_word(key: bytes | str) -> str:
    """The creature that the row ``key`` has the user's own word for, else empty."""
    name = key_text(key)
    if not name.startswith(PLUGIN_STATE_PREFIX):
        return ""
    try:
        creature, *what = json.loads(name.removeprefix(PLUGIN_STATE_PREFIX))
    except (TypeError, ValueError):
        return ""
    return creature if what == [GATE, OWN_WORD] else ""


def _gate_again(path: Path, creatures: list[str]) -> None:
    """Switch the gate on in those of ``creatures`` that were to go ahead."""
    state: Any = KVault(str(path), table="state")
    try:
        state.enable_auto_pack()
        for name in creatures:
            said = state.get(word_row(name))
            chosen = state.get(row := f"{name}:plugin_selection")
            if said and said[0] == FREE and chosen:
                state[row] = json.dumps(sorted({*json.loads(chosen), GATE}))
    finally:
        dispose(state)


__all__ = [
    "ALLOWED",
    "DECIDED",
    "FREE",
    "GATE",
    "GRANTED",
    "HELD",
    "OWN_WORD",
    "forget_allowed",
    "word_row",
]
