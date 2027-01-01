"""Write the metadata a machine sends into the mirror of its session."""

from collections.abc import Awaitable, Callable, Mapping, MutableMapping
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.settings import keep_settings
from kohakuterrarium.session.conversation.chosen import keep_branch_views
from kohakuterrarium.session.machines.holder import HOST_KEYS, REMOVED_KEY, name_team
from kohakuterrarium.session.machines.parts import COMPLETE_KEY, PART_KEY
from kohakuterrarium.session.machines.told import (
    note_choices,
    note_told,
    take_news,
)
from kohakuterrarium.session.named import NAME_BY_KEY, named_by_user
from kohakuterrarium.session.own.copies import KNOWN_KEY, sealed_here
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.repair.mark import SOURCE_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.sync.wire import KEPT, SETTINGS_KEY, VIEWS_KEY
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moment import by_clock_here

logger = get_logger(__name__)

# What the host knows better than the worker: the mirror's own file, which worker it
# belongs to, and its team.
_OWN_META = frozenset(
    {*HOST_KEYS, "format_version", SOURCE_KEY, PART_KEY, COMPLETE_KEY}
)
# The times in the metadata by which the lists sort.
_TIMES = ("last_active", "created_at")


def _write_removed(meta: MutableMapping[str, Any], at: float | None) -> None:
    if bool(meta.get(REMOVED_KEY)) != bool(at):
        meta[REMOVED_KEY] = at


class MirrorMetadataMixin:
    """Join the metadata of a session with what only the host knows of it."""

    # Owned by the files part.
    _saved_paths: PathList
    _stores: dict[str, SessionStore]
    path_of: Callable[[str], Path]
    release: Callable[[str], None]
    store_for: Callable[[str], SessionStore]
    _until_mended: Callable[[str], Awaitable[None]]
    # Owned by the owners part.
    _is_from: Callable[[Any, str], bool]

    def _init_metadata_state(self, clock_ahead: Callable[[str], float]) -> None:
        # How many seconds the clock of a worker is ahead.
        self._clock_ahead = clock_ahead
        # The teams of sessions that have sent nothing yet.
        self._teams: dict[str, tuple[list[dict[str, str]], float | None]] = {}

    async def note_team(
        self, session_id: str, members: list[dict[str, str]], at: float | None = None
    ) -> None:
        """Save the team that a session is in since ``at``, empty for none.

        A file that is not open is closed again, and one that is missing is not made:
        it gets its team with the first message of its worker.
        """
        if await self._note(session_id, name_team, members, at):
            self._teams.pop(session_id, None)
        else:
            self._teams[session_id] = members, at

    async def note_removed(self, session_id: str, at: float | None) -> None:
        """Save since when a session has no creature any more, None for one that has.

        Its worker writes the same into its own file, and may not get to send it.
        """
        await self._note(session_id, _write_removed, at)

    async def _note(
        self, session_id: str, write: Callable[..., None], *args: Any
    ) -> bool:
        """``write(meta, *args)`` into the file of a session; False when it has none yet."""
        await self._until_mended(session_id)
        is_open = session_id in self._stores
        if not is_open and not self.path_of(session_id).exists():
            return False
        store = self.store_for(session_id)
        if is_open:
            await store.run(write, store.meta, *args)
            return True
        # Without a pause, in which a message of the worker could begin to use it.
        try:
            write(store.meta, *args)
        finally:
            self.release(session_id)
        return True

    def _apply_meta(self, session_id: str, body: dict[str, Any], sender: str) -> None:
        """Initialise the mirror store's meta from the worker's snapshot.

        Worker metadata makes the mirror resumable. Per-key assignment preserves
        mirror-only annotations absent from the source snapshot.
        """
        meta = body.get("meta")
        if not isinstance(meta, dict):
            return None
        meta = {key: value for key, value in meta.items() if key not in _OWN_META}
        views, settings = meta.pop(VIEWS_KEY, None), meta.pop(SETTINGS_KEY, None)
        known = meta.pop(KNOWN_KEY, None)
        # The end of a session whose copy was deleted does not bring it back.
        if body.get("last") and not self.path_of(session_id).exists():
            return None
        try:
            if (marker := meta.pop(SUCCESSOR_KEY, None)) is not None:
                meta |= self._successor(marker, sender)
            store = self.store_for(session_id)
            store.meta.setdefault("format_version", FORMAT_VERSION)
            meta |= self._times_here(store, meta, sender)
            if sender and session_id not in self._saved_paths:
                store.meta.setdefault("on_node", sender)
            if (team := self._teams.pop(session_id, None)) is not None:
                name_team(store.meta, *team)
            if isinstance(kept := body.get(KEPT), dict):
                kept = {k: v for k, v in kept.items() if k not in _OWN_META}
                kept |= self._times_here(store, kept, sender)
                chosen = kept.pop(VIEWS_KEY, None), kept.pop(SETTINGS_KEY, None)
                known = kept.pop(KNOWN_KEY, known)
                meta = take_news(store, kept, *chosen) | meta
            meta |= sealed_here(store, meta, known)
            if named_by_user(store.meta) and not named_by_user(meta):
                # A person gave it that name here, while its machine knew nothing of it.
                meta = {k: v for k, v in meta.items() if k not in ("name", NAME_BY_KEY)}
            keep_branch_views(store, views)
            keep_settings(store, settings)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync mirror: store_for failed for %s", session_id)
            return None
        # Isolate key failures so one oversized value cannot block resumable fields.
        written = {}
        for key, value in meta.items():
            try:
                store.meta[key] = value
                written[key] = value
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception(
                    "session-sync mirror: meta key %r write failed for %s",
                    key,
                    session_id,
                )
        try:
            note_told(store.meta, written)
            chosen = {"views": views is not None, "settings": settings is not None}
            note_choices(store, **chosen)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync mirror: no marks for %s", session_id)
        return None

    def _times_here(
        self, store: SessionStore, meta: Mapping[str, Any], sender: str
    ) -> dict[str, Any]:
        """The times of ``meta`` by the clock here, where that of ``sender`` is wrong.

        One that the copy has just so is by the clock here already.
        """
        if not (ahead := self._clock_ahead(sender)):
            return {}
        return {
            key: by_clock_here(meta[key], ahead)
            for key in _TIMES
            if key in meta and meta[key] != store.meta.get(key)
        }

    def _successor(self, marker: Any, sender: str) -> dict[str, Any]:
        """The metadata for a worker's successor marker, with the paths kept here.

        Empty when the marker names anything but sessions of ``sender``.
        """
        try:
            named = [(t["session_id"], t["conversation_id"]) for t in marker["targets"]]
            kind, agents = marker["kind"], marker["agents"]
        except (KeyError, TypeError):
            named = []
        if not named or not all(self._is_from(sid, sender) for sid, _ in named):
            logger.warning(
                "session-sync mirror: successor named by %r refused: %r", sender, named
            )
            return {}
        targets = [
            {"path": str(self.path_of(sid).resolve()), "conversation_id": identity}
            for sid, identity in named
        ]
        return {
            SUCCESSOR_KEY: {
                "kind": kind,
                "state": "ready",
                "targets": targets,
                "agents": agents,
            }
        }


__all__ = ["MirrorMetadataMixin"]
