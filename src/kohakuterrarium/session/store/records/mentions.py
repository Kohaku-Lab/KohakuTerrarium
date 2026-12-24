"""Find words in any record of a session file, whatever table it is in (blocking)."""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.vault.apart.process import run_apart

_ANYWHERE = "SELECT " + " OR ".join(
    f'EXISTS (SELECT 1 FROM "{table}" WHERE instr(value, ?1))' for table in TABLE_NAMES
)


def mentioned(store: Any, words: Collection[str]) -> set[str]:
    """Those of ``words`` that a record of ``store`` contains."""
    if not words:
        return set()
    store.flush()
    asked = sorted(set(words))
    queries = [(_ANYWHERE, word.encode()) for word in asked]
    answers = run_apart("read", store.path, queries)
    return {word for word, [(there,)] in zip(asked, answers, strict=True) if there}


__all__ = ["mentioned"]
