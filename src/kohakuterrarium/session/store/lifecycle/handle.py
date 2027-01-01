"""Open, path, artifact, flush and close surface of ``SessionStore``."""

import asyncio
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import kept_path, normalize_session_stem
from kohakuterrarium.llm.media.stored import (
    FileState,
    artifacts_dir_for,
    delete_artifact_file,
    return_artifact_file,
    write_artifact_bytes,
)
from kohakuterrarium.session.store.events.counters import persist_event_counter
from kohakuterrarium.session.store.events.flush import EventFlushPipeline
from kohakuterrarium.session.store.lifecycle.resources import OpenedAnew
from kohakuterrarium.session.store.lifecycle.tables import (
    clean_settings,
    open_store_tables,
)
from kohakuterrarium.session.store.lifecycle.version import require_writable_format
from kohakuterrarium.session.vault.aside import keep_aside, take_in
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.utils.file.outlast import force_commits_to_disk
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class StoreHandleMixin:
    """The file handle of a store: where it lives, whether it is open, how it closes."""

    # Tables assigned by ``open_store_tables``.
    meta: Any
    state: Any
    events: Any
    channels: Any
    subagents: Any
    jobs: Any
    conversation: Any
    messages: Any
    turn_rollup: Any

    # The open store whose file this one is a copy of.
    original: Any = None

    # Owned by the events part.
    _flush: EventFlushPipeline | None
    _flush_every_n_events: int
    _flush_every_n_seconds: float
    _reserved_event_id: int
    _saving_changed: Callable[[Exception | None], None]
    # Owned by the parts for affinity and left events.
    run: Callable[..., Awaitable[Any]]
    take_left_events: Callable[[], int]

    def _init_handle(
        self,
        path: str | Path,
        *,
        read_only: bool,
        snapshot: bool,
        writer_lock: bool,
        brief: bool,
    ) -> None:
        self._path = str(coerce_fs_path(path))
        self._kept_path = kept_path(Path(self._path).absolute())
        # Read-only stores open existing files and never write to them.
        self._readonly = read_only
        self._snapshot = snapshot
        if read_only:
            Path(self._path).resolve(strict=True)
        else:
            require_writable_format(self._path)
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)

        # Artifact storage is created only on first use.
        self._artifacts_dir: Path | None = None
        # Told the name of each artifact that was written.
        self._artifact_subscribers: list[Callable[[str], None]] = []
        # Called when a creature shows another branch.
        self._choice_subscribers: list[Callable[[], None]] = []
        # Companion resources close in LIFO order before the store lock is released.
        self._companion_closers: list[Callable[[], None]] = []
        # Awaited while the store still takes rows.
        self._work_enders: list[Callable[[], Awaitable[None]]] = []
        self._moving_wal: Future[None] | None = None
        # Occupancy is enrolled before native open; the writer lock is optional.
        self._ready = False
        self._enroll_resources(writer_lock=writer_lock and not read_only, brief=brief)
        self._opening = OpenedAnew(self)
        self._writes = HeldWrites(self._saving_changed, file=self._opening)

    @property
    def read_only(self) -> bool:
        """Whether this store was opened only to read."""
        return self._readonly

    @property
    def unsaved_since(self) -> float | None:
        """Since when rows wait in memory because the file cannot be written, or None."""
        return self._writes.since

    @property
    def is_ready(self) -> bool:
        """Whether the tables finished opening (readers must wait until then)."""
        return self._ready

    def _open_tables(self) -> None:
        """Open every table; a writable store also gets its flush pipeline."""
        open_store_tables(
            self,
            self._path,
            read_only=self._readonly,
            snapshot=self._snapshot,
            writes=self._writes,
        )
        self._hold.take()
        if self._readonly:
            return
        self._opening.opened()
        take_in(self._path, self._writes)
        clean_settings(self)
        self._flush = EventFlushPipeline(
            self._writes,
            every_n=self._flush_every_n_events,
            every_seconds=self._flush_every_n_seconds,
        )

    @property
    def session_id(self) -> str:
        """Session id from meta (preferred) or the filename stem."""
        stored = self.meta.get("session_id") if "session_id" in self.meta else None
        if stored:
            return str(stored)
        return normalize_session_stem(Path(self._path))

    @property
    def path(self) -> str:
        """Path to the .kohakutr file, as whoever opened it wrote it."""
        return self._path

    @property
    def kept_path(self) -> str:
        """The one name of this session, see ``session.files.kept_path``; the same for
        every spelling of its folder and every format of its file."""
        return self._kept_path

    @property
    def artifacts_dir(self) -> Path:
        """Session-local directory for binary artifacts (``<stem>.artifacts/``)."""
        if self._artifacts_dir is None:
            self._artifacts_dir = artifacts_dir_for(Path(self._path))
        return self._artifacts_dir

    def write_artifact(self, filename: str, data: bytes) -> Path:
        """Write raw bytes to ``artifacts_dir/<filename>``. Traversal-safe."""
        path = write_artifact_bytes(self.artifacts_dir, filename, data)
        self._tell_artifact(path)
        return path

    def delete_artifact(
        self,
        filename: str,
        known: FileState | None = None,
        *,
        keep: bool = False,
    ) -> None:
        """Delete ``artifacts_dir/<filename>``; a mark says that it is gone.

        ``known`` is the state it had on the machine that deleted it first. With
        ``keep``, :meth:`return_artifact` can put it back.
        """
        mark = delete_artifact_file(self.artifacts_dir, filename, known, keep=keep)
        self._tell_artifact(mark)

    def return_artifact(self, filename: str) -> None:
        """Put back an artifact that was deleted and kept."""
        path = return_artifact_file(self.artifacts_dir, filename)
        if path is not None:
            self._tell_artifact(path)

    def _tell_artifact(self, path: Path) -> None:
        for told in tuple(self._artifact_subscribers):
            told(path.relative_to(self.artifacts_dir).as_posix())

    def subscribe_artifacts(self, callback: Callable[[str], None]) -> None:
        """Have ``callback`` told the name of each artifact written from now on."""
        self._artifact_subscribers.append(callback)

    def unsubscribe_artifacts(self, callback: Callable[[str], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._artifact_subscribers:
            self._artifact_subscribers.remove(callback)

    def tell_choice(self) -> None:
        """Tell that the branch a creature shows, or a setting of it, was written."""
        for told in tuple(self._choice_subscribers):
            told()

    def subscribe_choices(self, callback: Callable[[], None]) -> None:
        """Have ``callback`` called when a creature shows another branch or is set."""
        self._choice_subscribers.append(callback)

    def unsubscribe_choices(self, callback: Callable[[], None]) -> None:
        """Remove a callback; one that is not registered is no error."""
        if callback in self._choice_subscribers:
            self._choice_subscribers.remove(callback)

    def register_companion_closer(
        self, closer: Callable[[], None], *, in_file: bool = False
    ) -> None:
        """Have ``closer`` called when the store closes, the last one first.

        What it closes is open on the session file itself when ``in_file``; it is then
        also called, once, before the store opens its file anew.
        """
        closers = self._in_file_closers if in_file else self._companion_closers
        if closer not in closers:
            closers.append(closer)

    def register_work_ender(self, ender: Callable[[], Awaitable[None]]) -> None:
        """Have ``ender`` awaited by :meth:`end_work`, to write what is left to write."""
        self._work_enders.append(ender)

    async def end_work(self) -> None:
        """End the work beside the session; for whoever is about to close the store.

        What others left for this session is appended then.
        """
        self.note_leaving()
        enders, self._work_enders = self._work_enders, []
        for error in await asyncio.gather(
            *(ender() for ender in enders), return_exceptions=True
        ):
            if isinstance(error, Exception):
                logger.warning("Work beside a session not ended", error=str(error))
        try:
            await self.run(self.take_left_events)
        except Exception as error:
            logger.warning("Left events wait on", path=self._path, error=str(error))

    def soon(self) -> AbstractContextManager[None]:
        """What this thread writes inside may wait 0.1 seconds for rows that follow."""
        return self._writes.soon()

    def as_one(self) -> AbstractContextManager[None]:
        """What this thread writes inside is committed together when it ends."""
        return self._writes.as_one()

    def at_once(self) -> AbstractContextManager[None]:
        """What this thread writes inside is committed as it is written."""
        return self._writes.at_once()

    def secure(self) -> bool:
        """Have what was committed outlast a power cut; False while the file refuses."""
        return self._writes.failure is None and force_commits_to_disk(self._path)

    def flush(self) -> None:
        """Commit everything that waits in memory; a failure propagates."""
        if self._flush is not None:
            self._flush.flush()

    def flush_or_hold(self) -> None:
        """Commit what waits; while the file cannot be written it goes on waiting.

        Inside ``soon`` and ``as_one`` it does nothing.
        """
        self._flush_events_cache()

    def checkpoint(self, *, hold: bool = False) -> None:
        """Commit buffered rows and checkpoint the WAL — without closing.

        Raw file copies omit cached and WAL-only rows. Call this before copying
        bytes from an open store so metadata and recent events are complete.
        With ``hold``, for a caller that copies nothing, rows go on waiting while the
        file cannot be written.
        """
        commit = self.flush_or_hold if hold else self.flush
        try:
            commit()
        except Exception:  # pragma: no cover - the checkpoint still runs
            logger.warning("checkpoint: flush failed", exc_info=True)
        self._move_wal()

    def checkpoint_soon(self) -> None:
        """Commit what waits now, and checkpoint the WAL on the thread of the session."""
        self.flush_or_hold()
        if self._moving_wal is not None and not self._moving_wal.done():
            return
        try:
            self._moving_wal = self.submit(self._move_wal)
        except RuntimeError:
            logger.debug("checkpoint: the session is closing", path=self._path)

    def _move_wal(self) -> None:
        # One WAL serves every table of the file.
        try:
            self.events.checkpoint()
        except Exception:  # pragma: no cover - checkpoint is best effort
            logger.warning("checkpoint: WAL checkpoint failed", exc_info=True)

    def discard(self) -> None:
        """Close the store and delete the session, if this store made its file.

        Any other file stays, and so does one that another store writes to.
        One that is closed already stays as well: somebody else may have it now.
        """
        self.close(update_status=False, remove=self.made_file)

    def close(self, update_status: bool = True, *, remove: bool = False) -> None:
        """Idempotently flush and close the store and companion resources.

        Writable stores optionally transition to paused; read-only stores never
        mutate metadata. ``remove`` is what :meth:`discard` asks.
        """
        try:
            if not self._begin_close():
                return
        except BaseException:
            if self._closed:
                self._finish_resource_lease(False)
            raise
        try:
            if self._readonly:
                update_status = False
            if self._flush is not None:
                # The clean-close counter is written only once every row is committed.
                try:
                    self._flush.flush()
                    self.persist_digests()
                    self._flush.close()
                    persist_event_counter(
                        self.state, self.global_max_event_id, self._reserved_event_id
                    )
                except Exception as e:
                    logger.warning(
                        "Failed to commit buffered events on close",
                        error=str(e),
                        exc_info=True,
                    )
            if update_status:
                try:
                    self.update_status("paused")
                except Exception as e:
                    logger.warning(
                        "Failed to update session status on close",
                        error=str(e),
                        exc_info=True,
                    )
            waiting = self._writes.left()
            if not self._writes.keep_gone() and waiting:
                keep_aside(self._path, waiting)
                # Closing the file would wait for it once more.
                self._writes.let_go()
        except BaseException as primary:
            try:
                self._close_enrolled_resources()
            except BaseException as cleanup:
                raise primary from cleanup
            raise
        else:
            self._close_enrolled_resources(remove=remove)

    def __repr__(self) -> str:
        return f"SessionStore({self._path!r})"
