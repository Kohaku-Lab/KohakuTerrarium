"""The controller's end: keep what creatures on a worker keep in its sessions."""

from collections.abc import Callable, Collection, Mapping
from typing import Any

from kohakuterrarium.session.state_sync.values import (
    MOST_BYTES,
    digest,
    from_text,
    to_text,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.state_rows import (
    belongs_to_copy,
    keys_for_copy,
    rows_for_copy,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class StateReceiver:
    """Writes the rows into the store ``store_for`` names for a session.

    A row is gathered in memory, one at a time for each session, and written once it
    is complete.
    """

    TYPES = frozenset({"state", "state_piece"})

    def __init__(self, store_for: Callable[[str], SessionStore]) -> None:
        self._store_for = store_for
        # Per session, the digest of the row that is under way, and what came of it.
        self._begun: dict[str, tuple[str, list[str]]] = {}

    def forget(self, session_id: str) -> None:
        """Drop what is under way for a session."""
        self._begun.pop(session_id, None)

    async def handle(
        self, type_: str, session_id: str, body: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Answer one message of the worker whose session it is."""
        store = self._store_for(session_id)
        if type_ == "state":
            told = dict(body["marks"]), set(body["unsent"])
            return {"lacks": await store.run(_compare, store, *told)}
        key, size, mark = body["key"], body["size"], body["sha256"]
        if not belongs_to_copy(key):
            # Another version of KT may send rows that this one does not take.
            logger.debug("Row not taken into a copy", key=key, session_id=session_id)
            return {"kept": True}
        if not 0 < size <= MOST_BYTES:
            raise ValueError(f"a row of {size} bytes")
        begun, pieces = self._begun.get(session_id, ("", []))
        if begun != mark or body["offset"] == 0:
            pieces = []
        held = sum(map(len, pieces))
        if body["offset"] == held:
            pieces = [*pieces, body["data"]]
            held += len(body["data"])
        if held < size:
            self._begun[session_id] = (mark, pieces)
            return {"held": held}
        self.forget(session_id)
        text = "".join(pieces)
        if digest(text) != mark:
            raise ValueError(f"other content than announced for {key!r}")
        value = from_text(text)
        await store.run(store.state.__setitem__, key, value)
        return {"kept": True}


def _compare(
    store: SessionStore, marks: dict[str, str], unsent: Collection[str]
) -> list[str]:
    """Which of the marked rows the copy does not have like that.

    A row of the copy that is neither marked nor ``unsent`` is deleted.
    """
    for key in keys_for_copy(store).keys() - marks.keys() - unsent:
        store.state.delete(key)
    wanted = [key for key in marks if belongs_to_copy(key)]
    held = rows_for_copy(store, wanted)
    return [key for key in wanted if _mark(held, key) != marks[key]]


def _mark(held: Mapping[str, Any], key: str) -> str:
    if key not in held:
        return ""
    try:
        return digest(to_text(held[key]))
    except TypeError:
        return ""


__all__ = ["StateReceiver"]
