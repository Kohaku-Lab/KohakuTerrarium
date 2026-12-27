"""What becomes of the session file of ``kt run`` when the run ends."""

import time
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

from kohakuterrarium.cli.kept_aside import tell_unsaved
from kohakuterrarium.cli.session_file import session_dir, shown_title
from kohakuterrarium.core.events import EventType
from kohakuterrarium.terminal.launch.ktui_support import resume_note
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.session.store import SessionStore
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

_open_store = deferred("kohakuterrarium.session.store:SessionStore")
_was_used = deferred("kohakuterrarium.session.unused:was_used")
_artifacts_folder = deferred("kohakuterrarium.llm.media.stored:artifacts_folder")
_session_targets = deferred(
    "kohakuterrarium.studio.persistence.store:session_targets_of"
)
_delete_session = deferred(
    "kohakuterrarium.studio.persistence.store:delete_session_files"
)
title_in_meta = deferred("kohakuterrarium.terrarium.session.joined_name:title_in_meta")
_saved_meta = deferred("kohakuterrarium.session.readonly.metadata:read_session_meta")
_count_drives = deferred("kohakuterrarium.terrarium.drive.snapshot.saved:count_drives")

_OWN_EVENTS = (EventType.STARTUP, EventType.SHUTDOWN)


class RunEnd:
    """Says how to resume the session of a run, or removes a file nobody used.

    Enter it outside the engine: the file is looked at again after its store closed.
    """

    def __init__(self, notes: TextIO):
        self._notes = notes
        self._path: Path | None = None
        self._title = ""
        self._since = time.time()
        self._graph: Any = None

    async def __aenter__(self) -> "RunEnd":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        if tell_unsaved(self._since, self._notes):
            return
        if self._path is not None and not remove_unused(self._path):
            self._announce()

    def ready(self, engine: "Terrarium", graph_id: str) -> None:
        """Remember the graph as the command line made it, before anyone acts."""
        self._graph = deepcopy(engine._topology.graphs.get(graph_id))

    async def leave(
        self, engine: "Terrarium", graph_id: str, store: "SessionStore", removable: bool
    ) -> None:
        """Decide while the engine still runs; a session that was used is announced at once.

        ``removable`` is a file this run named itself.
        """
        self._path = Path(store.path)
        # The engine closed it when the last creature was removed.
        meta = _saved_meta(self._path) if store._closed else store.meta
        self._title = title_in_meta(dict(meta.items()))
        unused = False
        try:
            unused = removable and await self._looks_unused(engine, graph_id, store)
        finally:
            # What waits for the file may still be saved until the store closes.
            if not unused and store.unsaved_since is None:
                self._announce()
                self._path = None

    async def _looks_unused(
        self, engine: "Terrarium", graph_id: str, store: "SessionStore"
    ) -> bool:
        try:
            if engine._session_stores.get(graph_id) is not store:
                return False
            if engine._topology.graphs.get(graph_id) != self._graph:
                return False
            if any(
                env.event.type not in _OWN_EVENTS
                for creature in engine.list_creatures()
                if creature.graph_id == graph_id
                for env in creature.agent._event_inbox.envelopes()
            ):
                return False
            return not await store.run(_was_used, store)
        except Exception:
            logger.warning("The session was kept unread", exc_info=True)
            return False

    def _announce(self) -> None:
        shown = shown_title(self._path)
        note = resume_note(self._path, session_dir(), self._title, shown)
        print(f"\n{note}", file=self._notes)


def remove_unused(path: Path) -> bool:
    """Delete a closed session file in which nothing happened (blocking).

    A file that was used, has drives or files beside it, or cannot be read stays.
    """
    try:
        if _artifacts_folder(path).exists() or _count_drives(path):
            return False
        store = _open_store(path, read_only=True)
        try:
            if _was_used(store):
                return False
        finally:
            store.close(update_status=False)
        if _session_targets(path.stem, path.parent) != [path]:
            return False
        _delete_session(path.stem, path.parent)
    except Exception:
        logger.warning("The session file was kept", path=str(path), exc_info=True)
        return not path.exists()
    # The name is never used again, so nobody can come to need its lock files.
    for ending in (".lock", ".drives.migrate-lock"):
        try:
            path.with_name(path.name + ending).unlink(missing_ok=True)
        except OSError:
            logger.debug("A lock file is in use", path=str(path), ending=ending)
    return True
