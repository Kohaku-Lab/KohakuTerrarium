"""Find words in any record of a session file, whatever table it is in (blocking)."""

import sqlite3
from collections.abc import Collection
from contextlib import closing
from pathlib import Path
from typing import Any

from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES


def mentioned(store: Any, words: Collection[str]) -> set[str]:
    """Those of ``words`` that a record of ``store`` contains."""
    found: set[str] = set()
    if not words:
        return found
    store.flush()
    uri = f"{Path(store.path).resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for table in TABLE_NAMES:
            query = f'SELECT 1 FROM "{table}" WHERE instr(value, ?) LIMIT 1'
            for word in set(words) - found:
                if db.execute(query, (word.encode(),)).fetchone():
                    found.add(word)
    return found


__all__ = ["mentioned"]
