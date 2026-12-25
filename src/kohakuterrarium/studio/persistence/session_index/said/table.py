"""The two tables of the session index that keep what was said (blocking)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.session.search.query import join_words, split_words
from kohakuterrarium.session.vault.io import key_text, read_prefix
from kohakuterrarium.session.vault.library import KVault, TextVault
from kohakuterrarium.session.vault.pages import PAGE_SIZE
from kohakuterrarium.studio.persistence.session_index.said.blocks import (
    SaidBlock,
    SaidSince,
)

# Bump when the text of ``read_said`` changes.
SAID_VERSION = 2
_EVERY = 1_000_000


@dataclass(frozen=True)
class SaidHit:
    """The blocks of one session that have one word of a search."""

    table: "SaidTable"
    ids: frozenset[int]
    # Whether the word stands in nothing else that the search looks through.
    only_there: bool


class SaidTable:
    """Blocks of words by row id, and for each session file how far it was read.

    Only its :class:`SessionIndex` writes here, under its write lock.
    """

    def __init__(self, path: str) -> None:
        self._texts = TextVault(path, table="said", columns=["text"])
        self._texts.enable_auto_pack()
        self._state = KVault(path, table="said_state", page_size=PAGE_SIZE)
        self._state.enable_auto_pack()
        self._known: dict[str, dict[str, Any]] | None = None

    @property
    def tables(self) -> tuple[Any, ...]:
        return (self._texts, self._state)

    def state(self, filename: str) -> dict[str, Any] | None:
        """How far ``filename`` was read: its ``stamp``, ``after`` and ``rows``."""
        if self._known is None:
            self._known = {
                key_text(key): row
                for key, row in read_prefix(self._state, what="what was said")
                if isinstance(row, dict) and row["version"] == SAID_VERSION
            }
        return self._known.get(filename)

    def add(self, filename: str, stamp: Sequence[Any], said: SaidSince) -> None:
        """Keep more words of ``filename``, which was read at ``stamp``."""
        before = self.state(filename)
        if before is None:
            self.delete(filename)
        rows = list(before["rows"]) if before else []
        rows += self._insert(filename, said.blocks) if said.blocks else []
        state = {
            "version": SAID_VERSION,
            "stamp": list(stamp),
            "after": said.after,
            "rows": rows,
        }
        self._state.put(filename, state)
        self._known[filename] = state

    def _insert(self, filename: str, blocks: Iterable[SaidBlock]) -> list[int]:
        return self._texts.insert_many(
            (split_words(one.text), [filename, one.agent, one.turns]) for one in blocks
        )

    def delete(self, filename: str) -> None:
        """Forget a session file."""
        state = self._state.get(filename, None)
        for row in state["rows"] if state else ():
            if self._texts.exists(row):
                self._texts.delete(row)
        self._state.delete(filename)
        if self._known is not None:
            self._known.pop(filename, None)

    def read_again(self) -> None:
        """Have the states read anew: another process wrote."""
        self._known = None

    def clear(self) -> None:
        self._known = None
        self._texts.clear()
        self._state.clear()

    def hits(self, word: str) -> dict[str, tuple[float, frozenset[int]]]:
        """The files with ``word``, a full-text expression: the best score and the blocks."""
        found: dict[str, tuple[float, set[int]]] = {}
        for row, score, value in self._texts.search(word, _EVERY, escape=False):
            best, ids = found.setdefault(value[0], (float(score), set()))
            ids.add(row)
            if score > best:
                found[value[0]] = (float(score), ids)
        return {name: (score, frozenset(ids)) for name, (score, ids) in found.items()}

    def block(self, row: int) -> SaidBlock:
        """The words kept in ``row``."""
        text, (_filename, agent, turns) = self._texts.get_by_id(row)
        return SaidBlock(agent, join_words(text), [tuple(one) for one in turns])


__all__ = ["SAID_VERSION", "SaidHit", "SaidTable"]
