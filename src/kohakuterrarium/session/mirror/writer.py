"""The host's end of a mirrored session: write what its machine sends into a file."""

import shutil
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.protocols import LabRegistrar
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.artifact_sync.receive import ArtifactReceiver
from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.session.errors import SessionStoreClosedError
from kohakuterrarium.session.machines.parts import is_part
from kohakuterrarium.session.mirror.channel_sync import (
    ASK_KEY,
    CHANNEL_TYPE,
    channel_marks,
    keep_channel_message,
)
from kohakuterrarium.session.mirror.files import (
    DEFAULT_MIRROR_MAX_OPEN_STORES,
    MirrorFilesMixin,
    delete_database,
    is_file_name,
)
from kohakuterrarium.session.mirror.metadata import MirrorMetadataMixin
from kohakuterrarium.session.mirror.owners import MirrorOwnersMixin
from kohakuterrarium.session.mirror.parts import MirrorPartsMixin
from kohakuterrarium.session.run_sync.receive import RunReceiver
from kohakuterrarium.session.state_sync.receive import StateReceiver
from kohakuterrarium.session.store.records.conversation.key_order import event_in_order
from kohakuterrarium.session.store.lifecycle.alone import write_alone
from kohakuterrarium.session.sync.wire import NAMESPACE, event_ends
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

#: What ``SessionMirrorWriter.on_event`` hears when a session has closed on its machine.
SESSION_ENDED = "session_ended"

_TYPES = ("meta", "event", CHANNEL_TYPE, "withdraw", "ends", "part_done")


class SessionMirrorWriter(
    MirrorFilesMixin, MirrorOwnersMixin, MirrorMetadataMixin, MirrorPartsMixin
):
    """Subscribes to ``terrarium.session.sync`` events and writes a mirror.

    Install one per controller.  On each inbound ``event`` the writer
    opens (or reuses) a SessionStore at ``mirror_dir / <session_id>.kohakutr``
    and appends the event with the same agent / data the worker
    recorded.

    Mirror writes are best-effort because the worker store remains authoritative.
    A store that nobody uses for a while is closed until the next event, and an
    insertion-ordered LRU bounds how many are open at once.
    """

    def __init__(
        self,
        lab_node: LabRegistrar,
        mirror_dir: str | Path,
        *,
        max_open_stores: int = DEFAULT_MIRROR_MAX_OPEN_STORES,
        is_here: Callable[[str], bool] = lambda _session_id: False,
        clock_ahead: Callable[[str], float] = lambda _node: 0.0,
    ) -> None:
        self._node = lab_node
        self._init_files_state(mirror_dir, max_open_stores)
        self._init_owners_state(is_here)
        self._init_metadata_state(clock_ahead)
        self._init_parts_state()
        #: Hears the type of every event that a machine recorded in a session.
        self.on_event: Callable[[str, str], None] = _not_heard
        self._artifacts = ArtifactReceiver(
            lambda session_id: artifacts_folder(self.path_of(session_id)),
            self._store_for_message,
        )
        self._runs = RunReceiver(self._store_for_message)
        self._state = StateReceiver(self._store_for_message)
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def close(self) -> None:
        """Idempotently unregister and close every cached mirror store."""
        self._node.unregister_app_extension(NAMESPACE)
        self._close_files()

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any] | None:
        try:
            return await self._answer(msg)
        except (SessionLockedError, SessionStoreClosedError) as exc:
            # The mirror may be closed between two steps of an answer.
            if msg.type not in (*RunReceiver.TYPES, *StateReceiver.TYPES):
                raise
            # The worker asks again.
            return {"error": {"kind": "unsettled", "message": str(exc)}}

    async def _answer(self, msg: AppMessage) -> dict[str, Any] | None:
        body = msg.body or {}
        artifacts = msg.type in ArtifactReceiver.TYPES
        runs = msg.type in RunReceiver.TYPES
        state = msg.type in StateReceiver.TYPES
        if not (artifacts or runs or state) and msg.type not in _TYPES:
            return {
                "error": {
                    "kind": "unknown_type",
                    "message": f"unsupported {NAMESPACE} type: {msg.type!r}",
                }
            }
        session_id = body.get("session_id")
        if not is_file_name(session_id):
            logger.warning(
                "session-sync mirror: %s from %r refused, bad session id %r",
                msg.type,
                msg.sender_node,
                session_id,
            )
            return None
        if msg.type not in ("meta", "event"):
            await self._until_mended(session_id)
        elif not self._may_write(session_id, msg.sender_node):
            return None
        if (
            is_part(session_id)
            and not runs
            and not self._admits(session_id, body, msg.sender_node)
        ):
            return {"ends": None, "ok": msg.type == "part_done"}
        if msg.type == "meta":
            gone = (
                body.get("last")
                and session_id not in self._late
                and not self.path_of(session_id).exists()
            )
            if not isinstance(body.get("meta"), dict):
                logger.warning("session-sync mirror: bad meta for %s", session_id)
            elif gone or (self._opens(session_id) and not self._is_taken(session_id)):
                self._apply_meta(session_id, body, msg.sender_node)
            else:
                self._late.keep(session_id, "meta", (body, msg.sender_node))
            if body.get("last"):
                self.on_event(session_id, SESSION_ENDED)
            return None
        if msg.type == "withdraw":
            return self._withdraw(session_id, body, msg.sender_node)
        if artifacts:
            if not self._is_from(session_id, msg.sender_node):
                return {"missing": None, "taken": 0, "kept": False}
            return await self._artifacts.handle(
                msg.type, session_id, body, msg.sender_node
            )
        if state:
            if is_part(session_id) or not self._is_from(session_id, msg.sender_node):
                return {"lacks": None, "kept": False}
            return await self._state.handle(msg.type, session_id, body)
        if runs:
            if is_part(session_id):
                return await self._part_runs(msg, session_id, body)
            if not self._is_from(session_id, msg.sender_node):
                return {"runs": None, "kept": False}
            return await self._runs.handle(msg.type, session_id, body)
        if msg.type == "ends":
            return await self._ends(
                session_id, msg.sender_node, channels=bool(body.get(ASK_KEY))
            )
        if msg.type == CHANNEL_TYPE:
            return await self._keep_channel(session_id, body, msg.sender_node)
        if msg.type == "part_done":
            return self._part_done(session_id, msg.sender_node)
        return await self._keep_event(session_id, body, msg.sender_node)

    async def _keep_event(
        self, session_id: str, body: Mapping[str, Any], sender: str
    ) -> None:
        key = body.get("key")
        data = event_in_order(body.get("data") or {})
        if not isinstance(key, str):
            return
        try:
            agent = _agent_from_key(key)
            event_type = data.get("type", "")
            # SessionStore re-stamps the event type; preserve all other payload data.
            payload = {k: v for k, v in data.items() if k not in ("type",)}
            event = agent, event_type, payload
            if not self._opens(session_id):
                self._late.keep(session_id, "event", (event, sender))
            else:
                await self._write_event(session_id, event, sender)
            self.on_event(session_id, event_type)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync mirror: append failed for %s/%s", session_id, key
            )

    async def _ends(
        self, session_id: str, sender: str, *, channels: bool = False
    ) -> dict[str, Any]:
        """Answer what the mirror holds to the worker it came from.

        A worker whose session another machine has now is told which part to send.
        """
        while True:
            if self.owner_of(session_id) in ("", sender):
                await self._until_brought(session_id)
            if not self._is_from(session_id, sender):
                return {"ends": None, **self._parting(session_id, sender)}
            store = self._store_for_message(session_id)
            marks = {}
            if channels:
                marks[ASK_KEY] = await store.run(channel_marks, store)
            ends = await store.run(event_ends, store)
            # What came before the question may have been turned away meanwhile.
            if session_id not in self._late:
                return {"ends": ends, **marks}

    async def _keep_channel(
        self, session_id: str, body: Mapping[str, Any], sender: str
    ) -> None:
        if not self._is_from(session_id, sender):
            return
        late = session_id, "channel", (body, sender)
        if session_id in self._late:
            self._late.keep(*late)
            return
        try:
            store = self._store_for_message(session_id)
            await store.run(write_alone, store, keep_channel_message, store, body)
        except SessionLockedError:
            self._late.keep(*late)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync mirror: channel message failed for %s", session_id
            )

    def _withdraw(self, session_id: str, body: dict[str, Any], sender: str) -> None:
        """Delete the mirror of a session that its worker deleted.

        A saved file, a mirror that did not come from ``sender``, and one that
        holds anyone else's events stay.
        """
        names = body.get("names")
        if not isinstance(names, list):
            return
        path = self._mirror_dir / f"{session_id}.kohakutr"
        if session_id in self._saved_paths or session_id in self._deleted:
            return
        if not path.exists():
            return
        try:
            store = self.store_for(session_id)
            home = self.owner_of(session_id)
            if not sender or home != sender:
                logger.warning(
                    "session-sync mirror: %r may not withdraw %r of %r",
                    sender,
                    session_id,
                    home,
                )
                return
            if not set(store.discover_agents_from_events()) <= set(names):
                return
            self._stores.pop(session_id, None)
            self._unused.gone(session_id)
            store.close(update_status=False)
            for file in (path, Path(drive_sidecar_path(path))):
                delete_database(file)
            shutil.rmtree(artifacts_folder(path), ignore_errors=True)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync mirror: withdraw failed for %s", session_id)


def _not_heard(_session_id: str, _event_type: str) -> None:
    """Nobody listens to the sessions of other machines."""


def _agent_from_key(key: str) -> str:
    """Extract the agent namespace from a ``<agent>:e<seq>`` event key."""
    return key.rpartition(":e")[0] or "unknown"


__all__ = ["SESSION_ENDED", "SessionMirrorWriter"]
