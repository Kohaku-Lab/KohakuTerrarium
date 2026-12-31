"""Which machine a mirrored session belongs to, and who may write its mirror."""

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import (
    MACHINE_KEYS,
    ends_left_by,
    workers_of,
)
from kohakuterrarium.session.mirror.files import is_file_name
from kohakuterrarium.session.mirror.late import LateMessages
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class MirrorOwnersMixin:
    """Know the machine of each session, also while it is resumed on another one."""

    # Owned by the files part.
    _late: LateMessages
    _stores: dict[str, SessionStore]
    path_of: Callable[[str], Path]
    release: Callable[[str], None]
    store_for: Callable[[str], SessionStore]

    def _init_owners_state(self, is_here: Callable[[str], bool]) -> None:
        # Whether a session runs on this computer, whose file the mirror leaves alone.
        self._is_here = is_here
        # Sessions deleted here, which nothing brings back but a new resume.
        self._deleted: set[str] = set()
        # Those of them that can still come back.
        self._put_aside: set[str] = set()
        # Sessions being resumed, whose metadata does not name their worker yet.
        self._handed_to: dict[str, tuple[str, object]] = {}
        # Per session, the workers whose messages about it were refused.
        self._refused: set[tuple[str, str]] = set()

    def owner_of(self, session_id: str) -> str:
        """The node a session belongs to, empty when nobody has it."""
        if not is_file_name(session_id):
            return ""
        if session_id in self._handed_to:
            return self._handed_to[session_id][0]
        if self._is_here(session_id):
            return "_host"
        return self._saved(session_id, "on_node")

    def title_of(self, session_id: str) -> str:
        """The name the user gave a session, empty when it has none here."""
        return self._saved(session_id, "name") if is_file_name(session_id) else ""

    def ends_left_by(self, session_id: str, node: str) -> dict[str, int] | None:
        """What a session had when another machine took it from ``node``, if known."""
        if not is_file_name(session_id):
            return None
        return ends_left_by(self._meta_of(session_id, MACHINE_KEYS), node)

    def _saved(self, session_id: str, key: str) -> str:
        """What the file of a session says under ``key``, empty without a file."""
        return str(self._meta_of(session_id, (key,)).get(key) or "")

    def _meta_of(self, session_id: str, keys: tuple[str, ...]) -> Mapping[str, Any]:
        """The metadata of a session with at least ``keys``, empty without a file."""
        if session_id in self._stores:
            return self.store_for(session_id).meta
        path = self.path_of(session_id)
        return read_session_meta(path, keys=keys) if path.exists() else {}

    def is_deleted(self, session_id: str) -> bool:
        """Whether a session was deleted here since this computer started."""
        return session_id in self._deleted

    def is_put_aside(self, session_id: str) -> bool:
        """Whether a deleted session can still come back, with what waits for it."""
        return session_id in self._put_aside

    def _may_write(self, session_id: str, sender: str) -> bool:
        """Whether ``sender`` has the session, or is the first to send it."""
        if session_id in self._put_aside and self.path_of(session_id).exists():
            # Another program brought it back.
            self.take_again([session_id])
        if session_id in self._deleted:
            return False
        owner = self.owner_of(session_id)
        if owner in ("", sender):
            return True
        if (session_id, sender) not in self._refused:
            self._refused.add((session_id, sender))
            logger.warning(
                "session-sync mirror: refusing %r, it belongs to another worker",
                session_id,
                sender=sender,
                owner=owner,
            )
        return False

    def _is_from(self, session_id: Any, sender: str) -> bool:
        """Whether there is a mirror of ``session_id`` and it came from ``sender``.

        One that is being deleted counts as gone.
        """
        return (
            bool(sender)
            and is_file_name(session_id)
            and session_id not in self._deleted
            and self.path_of(session_id).exists()
            and self.owner_of(session_id) == sender
        )

    def _had(self, session_id: str, sender: str) -> bool:
        """Whether ``sender`` has, or once had, a session that is still here."""
        if session_id in self._deleted or not self.path_of(session_id).exists():
            return False
        return sender in workers_of(self._meta_of(session_id, MACHINE_KEYS))

    def hand_over(self, session_id: str, node: str, *, by: object) -> None:
        """Take a session from ``node`` only, while ``by`` has it resumed there."""
        self.take_again([session_id])
        # Its machine sends that again, as a part of its own.
        self._late.take(session_id)
        self._handed_to[session_id] = (node, by)
        self._refused.discard((session_id, node))

    def settle(self, by: object) -> None:
        """End the hand-overs of ``by``: the files name the workers from now on."""
        self._handed_to = {
            session_id: handed
            for session_id, handed in self._handed_to.items()
            if handed[1] is not by
        }

    def drop(self, session_ids: Iterable[str], *, put_aside: bool = False) -> None:
        """Let go of the mirrors of sessions that are deleted, and take no more.

        Those that are only ``put_aside`` can still come back.
        """
        for session_id in session_ids:
            self._deleted.add(session_id)
            if put_aside:
                self._put_aside.add(session_id)
            else:
                self._put_aside.discard(session_id)
            self._late.take(session_id)
            self.release(session_id)

    def take_again(self, session_ids: Iterable[str]) -> None:
        """Undo :meth:`drop` for sessions whose files could not be deleted, or are back."""
        session_ids = {*session_ids}
        self._deleted -= session_ids
        self._put_aside -= session_ids


__all__ = ["MirrorOwnersMixin"]
