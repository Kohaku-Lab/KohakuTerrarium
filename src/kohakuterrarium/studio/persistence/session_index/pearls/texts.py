"""The text of pearls for a search: read from its file once, then kept in the index.

Blocking. No session file is opened; a pearl's content is a file beside it.
"""

import time
from typing import Any

from kohakuterrarium.session.pearls.record import PICTURES
from kohakuterrarium.session.pearls.words import read_words
from kohakuterrarium.session.store.records.artifacts import artifacts_folder
from kohakuterrarium.studio.persistence.session_index.pearls.collect import Shelf

# Bump when the text of ``read_words`` changes.
TEXTS_VERSION = 1

Words = tuple[str, bool]


class PearlTexts:
    """The texts of the pearls on ``shelf`` for one search.

    Files are read until ``until`` (monotonic), those of one session at least;
    ``unread`` names the sessions that did not fit.
    """

    def __init__(self, shelf: Shelf, *, until: float) -> None:
        self._shelf = shelf
        self._until = until
        self._kept: dict[str, dict[str, Words]] = {}
        self._read: set[str] = set()
        self.unread: set[str] = set()

    def of(self, pearl: dict[str, Any]) -> Words | None:
        """Its text and whether that is cut; ``None`` when it is not read yet."""
        session, artifact = pearl["session"], pearl["artifact"]
        if pearl["kind"] in PICTURES or not artifact:
            return "", False
        kept = self._of_session(session)
        if artifact in kept:
            return kept[artifact]
        others_read = self._read and session not in self._read
        if others_read and time.monotonic() >= self._until:
            self.unread.add(session)
            return None
        index, filename = self._shelf.places[session]
        folder = artifacts_folder(index.path_of(filename))
        read = read_words(folder, pearl["kind"], artifact)
        if read is None:
            return "", False
        self._read.add(session)
        kept[artifact] = read
        return read

    def keep(self) -> None:
        """Store what was read, for the next search."""
        for session in self._read:
            index, filename = self._shelf.places[session]
            index.keep_pearl_texts(
                filename, {"version": TEXTS_VERSION, "texts": self._kept[session]}
            )

    def _of_session(self, session: str) -> dict[str, Words]:
        if session not in self._kept:
            index, filename = self._shelf.places[session]
            record = index.pearl_texts(filename) or {}
            current = record.get("version") == TEXTS_VERSION
            texts = record["texts"] if current else {}
            self._kept[session] = {name: tuple(one) for name, one in texts.items()}
        return self._kept[session]


__all__ = ["PearlTexts", "TEXTS_VERSION"]
