"""The controller's end: keep what creatures on a worker keep in its sessions."""

from collections.abc import Callable, Collection, Mapping
from typing import Any

from kohakuterrarium.session.state_sync.shelves import SHELVES, Shelf
from kohakuterrarium.session.state_sync.values import digest, from_text, to_text
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.alone import write_alone
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class StateReceiver:
    """Writes the rows into the store ``store_for`` names for a session.

    A row is gathered in memory, one at a time for each session, and written once it
    is complete.
    """

    _SHELVES = {type_: one for one in SHELVES for type_ in (one.type, one.piece_type)}
    TYPES = frozenset(_SHELVES)

    def __init__(self, store_for: Callable[[str], SessionStore]) -> None:
        self._store_for = store_for
        # Per session and shelf, the digest of the row under way, and what came of it.
        self._begun: dict[tuple[str, str], tuple[str, list[str]]] = {}

    def forget(self, session_id: str) -> None:
        """Drop what is under way for a session."""
        for shelf in SHELVES:
            self._begun.pop((session_id, shelf.type), None)

    async def handle(
        self, type_: str, session_id: str, body: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Answer one message of the worker whose session it is."""
        store, shelf = self._store_for(session_id), self._SHELVES[type_]
        if type_ == shelf.type:
            if not await store.run(shelf.takes, store):
                message = f"the copy is of a format without {shelf.what}"
                return {"error": {"kind": "unknown_type", "message": message}}
            told = dict(body["marks"]), set(body["unsent"])
            return {
                "lacks": await store.run(
                    write_alone, store, _compare, shelf, store, *told
                )
            }
        place = (session_id, shelf.type)
        key, size, mark = body["key"], body["size"], body["sha256"]
        if not shelf.belongs(key):
            # Another version of KT may send rows that this one does not take.
            logger.debug("Row not taken into a copy", key=key, session_id=session_id)
            return {"kept": True}
        if not 0 < size <= shelf.most:
            raise ValueError(f"a row of {size} bytes")
        begun, pieces = self._begun.get(place, ("", []))
        if begun != mark or body["offset"] == 0:
            pieces = []
        held = sum(map(len, pieces))
        if body["offset"] == held:
            pieces = [*pieces, body["data"]]
            held += len(body["data"])
        if held < size:
            self._begun[place] = (mark, pieces)
            return {"held": held}
        self._begun.pop(place, None)
        text = "".join(pieces)
        if digest(text) != mark:
            raise ValueError(f"other content than announced for {key!r}")
        value = from_text(text)
        await store.run(write_alone, store, shelf.write, store, key, value)
        return {"kept": True}


def _compare(
    shelf: Shelf, store: SessionStore, marks: dict[str, str], unsent: Collection[str]
) -> list[str]:
    """Which of the marked rows the copy does not have like that.

    A row of the copy that is neither marked nor ``unsent`` is deleted.
    """
    there, held = shelf.read(store, None)
    if gone := there.keys() - marks.keys() - unsent:
        shelf.delete(store, gone)
    wanted = [key for key in marks if shelf.belongs(key)]
    return [key for key in wanted if _mark(held, key) != marks[key]]


def _mark(held: Mapping[str, Any], key: str) -> str:
    if key not in held:
        return ""
    try:
        return digest(to_text(held[key]))
    except TypeError:
        return ""


__all__ = ["StateReceiver"]
