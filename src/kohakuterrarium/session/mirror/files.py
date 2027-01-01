"""The files of the mirrors a host keeps, and which of them are open."""

import asyncio
import time
from collections import deque
from collections.abc import Callable, Iterable
from contextlib import suppress
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.files import kept_path, lasting_path
from kohakuterrarium.session.machines.parts import PARTS_FOLDER, is_part
from kohakuterrarium.session.mirror.channel_sync import keep_channel_message
from kohakuterrarium.session.mirror.late import LateMessages
from kohakuterrarium.session.mirror.left_open import Unused
from kohakuterrarium.session.mirror.waiting import WaitingEvents, write_events
from kohakuterrarium.session.occupancy.registry import is_replaced
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.run_state import read_lifecycle
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.alone import alone_in, is_open_to_write
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DEFAULT_MIRROR_MAX_OPEN_STORES = 64

# In the mirror directory: the saved files that sessions are mirrored into.
SAVED_PATHS_FILE = "continued.json"

# Between two looks whether a mirror is mended.
_LOOK_SECONDS = 0.05
# How long a machine waits for its answer while somebody has the file open; it gives up
# after half a minute.
_PATIENCE_SECONDS = 10.0


class MirrorFilesMixin:
    """Open the file of a mirror when it is needed, and close it when it is not."""

    # Owned by the owners part.
    _deleted: set[str]
    take_again: Callable[[Iterable[str]], None]
    _may_write: Callable[[str, str], bool]
    # Owned by the metadata part.
    _apply_meta: Callable[..., None]
    # Owned by the writer.
    _state: Any

    def _init_files_state(self, mirror_dir: str | Path, max_open_stores: int) -> None:
        self._mirror_dir = Path(mirror_dir)
        self._kept_dir = real_path(mirror_dir)
        self._stores: dict[str, SessionStore] = {}
        self._max_open_stores = max(1, max_open_stores)
        self._unused = Unused(self._rest_unused)
        # Saved files outside ``mirror_dir`` that a worker continues.
        self._saved_paths = PathList(self._mirror_dir / SAVED_PATHS_FILE)
        # Per open store, the events that wait to be written.
        self._waiting: WeakKeyDictionary[SessionStore, WaitingEvents] = (
            WeakKeyDictionary()
        )
        # What came for mirrors that cannot be written, each with its machine.
        self._late = LateMessages(self._bring_late)
        # Whether messages that are still being answered may not write any more.
        self._is_closed = False

    @property
    def folder(self) -> Path:
        """The folder of the mirrors, below that of the saved sessions."""
        return self._mirror_dir

    @property
    def parts_folder(self) -> Path:
        """The folder of what machines recorded of sessions that others have now."""
        return self._mirror_dir / PARTS_FOLDER

    def path_of(self, session_id: str) -> Path:
        """The newest file of ``session_id``, which it is mirrored into."""
        if is_part(session_id):
            return self.parts_folder / f"{session_id}.kohakutr"
        saved = self._saved_paths.get(session_id)
        if saved is not None and (path := current_file(saved)).exists():
            return path
        return current_file(self._mirror_dir / f"{session_id}.kohakutr")

    def kept_path_of(self, session_id: str) -> str:
        """The ``kept_path`` of ``session_id``, for which the disk is looked at only when
        it goes on in a saved file."""
        path = self.path_of(session_id)
        if path.parent == self._mirror_dir:
            return lasting_path(self._kept_dir / path.name)
        return kept_path(path)

    def continue_in(self, session_id: str, path: str | Path) -> None:
        """Mirror ``session_id`` into the saved file at ``path`` from now on.

        Everything mirrored so far is flushed, and the file is opened again for
        the next event, so records another writer added meanwhile are kept.
        """
        self.release(session_id)
        self.take_again([session_id])
        self._saved_paths.add(session_id, path)

    async def _until_mended(self, session_id: str) -> None:
        """Wait while the damaged mirror of a session is mended, which nobody may open then."""
        while is_replaced(self.path_of(session_id)):
            await asyncio.sleep(_LOOK_SECONDS)

    def store_for(self, session_id: str) -> SessionStore:
        """Return the mirror store for ``session_id``, opening it lazily.

        Cache hits refresh insertion order so active stores avoid LRU eviction.
        Raises ``ValueError`` for a ``session_id`` that is not a file name.
        """
        if not is_file_name(session_id):
            raise ValueError(f"not a session id: {session_id!r}")
        self._unused.used(session_id)
        existing = self._stores.pop(session_id, None)
        if existing is not None:
            self._stores[session_id] = existing  # Refresh insertion order.
            return existing
        while len(self._stores) >= self._max_open_stores:
            self._rest(next(iter(self._stores)))
        path = self.path_of(session_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        store = self._open(path)
        self._stores[session_id] = store
        self._write_late(session_id, store)
        return store

    def _store_for_message(self, session_id: str) -> SessionStore:
        """:meth:`store_for` while the mirrors are not closed.

        Raises :class:`SessionLockedError` afterwards: the machine sends it again to
        whoever keeps the mirrors then.
        """
        if self._is_closed:
            raise SessionLockedError(f"No longer mirrored here: {session_id}")
        return self.store_for(session_id)

    def _open(self, path: Path) -> SessionStore:
        """Open a mirror; one that could not be created leaves no file behind."""
        begins = path.is_relative_to(self._mirror_dir) and _holds_nothing(path)
        if begins:
            delete_database(path)
        try:
            return SessionStore(str(path))
        except Exception:
            if begins:
                with suppress(OSError):
                    delete_database(path)
            raise

    def _opens(self, session_id: str) -> bool:
        """Whether the mirror can be written now; else what comes for it has to wait."""
        if session_id in self._late or self._is_closed:
            return False
        try:
            self.store_for(session_id)
        except Exception as exc:
            logger.warning(
                "session-sync: the mirror of %r cannot be opened, what comes for it waits",
                session_id,
                error=str(exc),
            )
            return False
        return True

    def _is_taken(self, session_id: str) -> bool:
        """Whether somebody else has the file open to write, as ``kt resume --here``."""
        return is_open_to_write(self.path_of(session_id))

    async def _write_event(self, session_id: str, event: Any, sender: str) -> None:
        """Write an event of ``sender`` with what waits before it, or have it wait."""
        store = self._store_for_message(session_id)
        waiting = self._waiting.setdefault(store, WaitingEvents())
        waiting.add(event)
        try:
            await store.run(waiting.write, store, sender)
            return
        except SessionLockedError as error:
            logger.info(
                "session-sync: somebody else writes the copy of %r, what comes for it waits",
                session_id,
                error=str(error),
            )
        for one in waiting.take_all():
            self._late.keep(session_id, "event", (one, sender))
        if self._stores.get(session_id) is store:
            # The next one counts the events of the file anew.
            self.release(session_id)

    def _bring_late(self, session_id: str) -> None:
        """Write what is late for a session; raises while that cannot be written."""
        if self._is_taken(session_id):
            raise SessionLockedError(f"Session is open: {self.path_of(session_id)}")
        self.release(session_id)
        self.store_for(session_id)
        if session_id in self._late:
            raise SessionLockedError(f"Session is open: {self.path_of(session_id)}")

    async def _until_brought(self, session_id: str) -> None:
        """Wait until nothing is late for a session; raises when that lasts too long, or
        the mirrors were closed meanwhile."""
        end = time.monotonic() + _PATIENCE_SECONDS
        while session_id in self._late:
            try:
                self._bring_late(session_id)
            except SessionLockedError:
                if time.monotonic() > end:
                    raise
                await asyncio.sleep(_LOOK_SECONDS)
        if self._is_closed:
            raise SessionLockedError(f"No longer mirrored here: {session_id}")

    def _write_late(self, session_id: str, store: SessionStore) -> None:
        """Write what is late from the machine that has the session.

        Another one sends its messages again, as a part of its own.
        """
        late = self._late.take(session_id)
        if not late:
            return
        left = deque(late)
        try:
            with alone_in(store.path):
                while left:
                    kind, (item, sender) = left[0]
                    if self._may_write(session_id, sender):
                        self._write_one(session_id, store, kind, item, sender)
                    left.popleft()
                store.flush_or_hold()
        except SessionLockedError:
            self._late.give_back(session_id, list(left))

    def _write_one(
        self, session_id: str, store: SessionStore, kind: str, item: Any, sender: str
    ) -> None:
        """Write a late message; raises :class:`SessionLockedError` for one that waits on."""
        try:
            if kind == "meta":
                self._apply_meta(session_id, item, sender)
            elif kind == "channel":
                keep_channel_message(store, item)
            else:
                write_events(store, [item], sender)
        except SessionLockedError:
            raise
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync: late %s failed for %s", kind, session_id)

    def _close_files(self) -> None:
        self._late.stop()
        self._is_closed = True
        for store in self._stores.values():
            try:
                self._close_store(store)
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception("session-sync: failed to close mirror store")
        self._stores.clear()
        self._unused.stop()

    @staticmethod
    def _close_store(store: SessionStore) -> None:
        """Close a mirror as paused, unless its session is completed."""
        store.close(update_status=store.meta.get("status") != "completed")

    def _rest_unused(self, session_id: str) -> None:
        """Close a store that nobody used for a while, once its rows are in the file."""
        store = self._stores.get(session_id)
        if store is None:
            return
        if self._waiting.get(store) or store.unsaved_since is not None:
            self._unused.used(session_id)
            return
        self._rest(session_id)

    def _rest(self, session_id: str) -> None:
        """Close the store of a session; the next event opens it again.

        One that still runs on its machine is not called paused.
        """
        self._unused.gone(session_id)
        store = self._stores.pop(session_id)
        try:
            if read_lifecycle(store.meta).get("live"):
                store.close(update_status=False)
            else:
                self._close_store(store)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync: failed to close mirror of %r", session_id)

    def checkpoint(self, session_id: str) -> None:
        """Checkpoint an open mirror store so a raw byte read sees it all.

        Live metadata and recent events may remain in caches or the WAL. Evicted
        stores are already checkpointed, so closed sessions are a no-op.
        """
        store = self._stores.get(session_id)
        if store is None:
            return
        try:
            store.checkpoint()
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync mirror: checkpoint failed for %s", session_id
            )

    def release(self, session_id: str) -> None:
        """Close the mirror of a session, with everything written that came for it."""
        self._state.forget(session_id)
        self._unused.gone(session_id)
        store = self._stores.pop(session_id, None)
        if store is None:
            return
        try:
            store.close(update_status=False)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync: failed to close mirror store %r", session_id
            )


def _holds_nothing(path: Path) -> bool:
    """Whether there is no session file, or an empty one that a full disk left."""
    wal = path.with_name(path.name + "-wal")
    return not any(one.exists() and one.stat().st_size for one in (path, wal))


def delete_database(path: Path) -> None:
    for ending in ("", "-wal", "-shm"):
        path.with_name(path.name + ending).unlink(missing_ok=True)


def is_file_name(session_id: Any) -> bool:
    """Whether a session id is one plain file name, without any path in it."""
    return (
        isinstance(session_id, str)
        and session_id.strip() not in ("", ".", "..")
        and all(char >= " " for char in session_id)
        and not set(session_id) & set("/\\:")
    )


__all__ = [
    "DEFAULT_MIRROR_MAX_OPEN_STORES",
    "SAVED_PATHS_FILE",
    "MirrorFilesMixin",
    "delete_database",
    "is_file_name",
]
