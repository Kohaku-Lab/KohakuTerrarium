"""Mirror worker-owned session events to controller-local stores.

Each worker remains the authoritative single writer. Events for a session pass
through one outbound queue, preserving order while the controller mirror stays
eventually consistent for local Studio reads.
"""

import asyncio
import shutil
from collections import deque
from collections.abc import Callable, Collection, Iterable, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.core.config.settings import (
    keep_settings,
    saved_settings,
)
from kohakuterrarium.session.conversation.continuation import (
    keep_branch_views,
    saved_branch_views,
)
from kohakuterrarium.core.memory.team.board import keep_from_events
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory._internal.client import LinkLostError
from kohakuterrarium.laboratory.protocols import (
    LabLink,
    LabNotifier,
    LabRegistrar,
    LabSender,
)
from kohakuterrarium.session.artifact_sync.receive import ArtifactReceiver
from kohakuterrarium.session.artifact_sync.send import ArtifactTee
from kohakuterrarium.session.mirror.channel_sync import (
    ASK_KEY,
    CHANNEL_TYPE,
    ChannelTee,
    channel_marks,
    keep_channel_message,
)
from kohakuterrarium.session.drives.changes import Written, watch_rows
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.mirror.late import LateMessages
from kohakuterrarium.session.mirror.left_open import Unused
from kohakuterrarium.session.machines.holder import (
    HOST_KEYS,
    MACHINE_KEYS,
    ends_left_by,
    name_team,
    workers_of,
)
from kohakuterrarium.session.machines.parts import (
    COMPLETE_KEY,
    PART_KEY,
    branch_of,
    PARTS_FOLDER,
    is_part,
    part_from,
)
from kohakuterrarium.session.machines.told import (
    note_choices,
    note_told,
    take_news,
)
from kohakuterrarium.session.output.text_buffer import (
    cut_off_texts,
    record_cut_off_texts,
)
from kohakuterrarium.session.named import NAME_BY_KEY, named_by_user
from kohakuterrarium.session.own.copies import KNOWN_KEY, known_to_tell, sealed_here
from kohakuterrarium.session.path_list import PathList
from kohakuterrarium.session.run_state import LIFECYCLE_KEY, read_lifecycle, stop_reason
from kohakuterrarium.session.state_sync.receive import StateReceiver
from kohakuterrarium.session.state_sync.send import EVERY, StateTee
from kohakuterrarium.session.state_sync.shelves import (
    CONVERSATIONS,
    DRIVES,
    STATE,
    Shelf,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.repair.mark import SOURCE_KEY
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY, current_file
from kohakuterrarium.session.run_sync.marks import HELD, MISSING
from kohakuterrarium.session.run_sync.receive import RunReceiver, runs_missing
from kohakuterrarium.session.run_sync.send import RunTee
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import finish_owned, open_owned_store
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.store.records.guests import GUESTS
from kohakuterrarium.session.store.records.questions import OPEN_QUESTIONS
from kohakuterrarium.session.store.records.conversation.key_order import (
    event_in_order,
    keep_event_order,
)
from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.moment import by_clock_here

logger = get_logger(__name__)

NAMESPACE = "terrarium.session.sync"

# What the host knows better than the worker: the mirror's own file, which worker it
# belongs to, and its team.
_OWN_META = frozenset(
    {*HOST_KEYS, "format_version", SOURCE_KEY, PART_KEY, COMPLETE_KEY}
)
# The times in the metadata by which the lists sort.
_TIMES = ("last_active", "created_at")
# A controller that does not know format 4 gives its mirror the format named here. The
# events are written alike in both.
_FORMAT_OF_MIRROR = 3

# Events read from the store at once when the mirror is brought up to date.
_HISTORY_BATCH = 256

# Waiting events the mirror writes at once.
_WRITE_BATCH = 256

#: What ``SessionMirrorWriter.on_event`` hears when a session has closed on its machine.
SESSION_ENDED = "session_ended"

# How long the controller has to say what its mirror holds.
_ANSWER_SECONDS = 30.0

# Tells which session a session file belongs to, None when unknown.
SessionAt = Callable[[str], str | None]


class SessionEventTee:
    """Forwards :class:`SessionStore` events to the controller.

    ``attach`` and ``detach`` are idempotent. Store callbacks enqueue work
    synchronously, while an asynchronous pump sends ordered notifications.
    Transient notification failures retain and retry the current event, and
    events the queue has no room for are read from the store later. After a lost
    connection the mirror is asked what it has, and gets the rest of the store
    before anything newer. The artifacts follow on their own, so that events never
    wait for a large file. What the creatures and their Drives keep and their saved
    conversations go when no record has to, and the sub-agent runs when nothing else has to.

    ``held`` is how many events of each namespace the mirror already has; the
    rest is sent first. None means it has everything recorded so far.
    ``session_at`` names the session that continues an absorbed one.
    """

    def __init__(
        self,
        session_id: str,
        store: SessionStore,
        lab_node: LabNotifier,
        *,
        target_node: str = "_host",
        loop: asyncio.AbstractEventLoop | None = None,
        held: Mapping[str, int] | None = None,
        session_at: SessionAt | None = None,
    ) -> None:
        self._session_id = session_id
        self._session_at = session_at or (lambda path: None)
        self._store = store
        self._node = lab_node
        self._target = target_node
        # Construction can occur outside a running loop; resolve it on attach.
        self._loop = loop
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=1024)
        self._pump_task: asyncio.Task | None = None
        self._attached = False
        # The queued metadata nothing was queued behind, which more can join.
        self._last_queued: dict[str, Any] | None = None
        # The metadata as last queued for the mirror.
        self._meta: dict[str, Any] = {}
        # Per namespace, the sequence after the last event the mirror got.
        self._held = store.event_ends() if held is None else dict(held)
        self._held_at_start = dict(self._held)
        # The connection everything was sent over since the mirror was last asked.
        self._link: int | None = (
            lab_node.link if isinstance(lab_node, LabLink) else None
        )
        # The metadata sent since the mirror last answered.
        self._unconfirmed: dict[str, Any] = {}
        # Whether the store holds events the mirror lacks from the start.
        self._behind = held is not None
        # Per namespace, where reading from the store ended, and what it lacked.
        self._read_to: dict[str, int] = {}
        self._late: set[str] = set()
        # The event ends, metadata and channel ends of the store when it was finished.
        self._final: tuple[dict[str, int], dict[str, Any], dict[str, int]] | None = None
        self._last_meta: dict[str, Any] | None = None
        self._artifacts: ArtifactTee | None = None
        self._runs: RunTee | None = None
        self._state: StateTee | None = None
        self._drives: StateTee | None = None
        self._conversations: StateTee | None = None
        self._hear_no_drives: Callable[[], None] = lambda: None
        # Set while the queue holds nothing and nothing out of it is on its way.
        self._quiet = asyncio.Event()
        self._channels = ChannelTee(self._ask_channels, self._read, self._send_channel)
        # Whether the queue has an item for the channels.
        self._channels_wait = False
        # Set once the mirror has every record of a session that has ended.
        self.records_sent = asyncio.Event()
        # Whether the controller has all artifacts and sub-agent runs as well.
        self.rest_sent = True
        # What the metadata said of the session's run before it ran here.
        self.lifecycle_before: dict[str, Any] = {}
        # The file the session ran in before its last program ended, if that is known.
        self.ran_in: Path | None = None

    @property
    def held(self) -> dict[str, int]:
        """How many events of each namespace the mirror has."""
        return dict(self._held)

    @property
    def source_id(self) -> str:
        """The session id written in the store's metadata."""
        return str(self._meta.get("session_id") or "")

    def attach(self) -> None:
        """Subscribe to the store and start the outbound pump.

        The caller must have a running event loop. Metadata is queued before
        subscription so the mirror is resumable before its first event arrives.
        """
        if self._attached:
            return
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
        self.send_meta()
        if self._behind:
            self._enqueue(("missed", {}), "missed")
        self._store.subscribe(self._on_event)
        self._store.subscribe_choices(self._on_choice)
        self._store.subscribe_channels(self._on_channels)
        if self._store.channel_ends():
            self._enqueue_channels()
        self._pump_task = self._loop.create_task(self._run_pump())
        if self._link is not None:
            self._artifacts = self._send_artifacts()
            self._store.subscribe_artifacts(self._artifacts.note)
            if not is_part(self._session_id):
                self._runs = self._send_runs()
                self._store.subscribe_runs(self._runs.note)
                self._state = self._send_rows(STATE)
                self._store.subscribe_state(self._state.note)
                self._drives = self._send_rows(DRIVES)
                drives = file_key(drive_sidecar_path(self._store.path))
                self._hear_no_drives = watch_rows(drives, self._on_drives)
                if CONVERSATIONS.takes(self._store):
                    self._conversations = self._send_rows(CONVERSATIONS)
                    self._store.subscribe_conversation(self._conversations.note)
        self._attached = True

    def _send_artifacts(self) -> ArtifactTee:
        folder = artifacts_folder(Path(self._store.path))
        return ArtifactTee(
            self._session_id, folder, self._node, NAMESPACE, self._target
        )

    def _send_runs(self) -> RunTee:
        return RunTee(
            self._session_id,
            self._read,
            self._node,
            NAMESPACE,
            self._target,
            free=self._nothing_to_send,
        )

    def _on_drives(self, written: Written) -> None:
        for key in (EVERY,) if written is None else written:
            self._drives.note(key)

    @property
    def _by_row(self) -> list[StateTee]:
        """What sends the rows beside the records."""
        every = (self._state, self._drives, self._conversations)
        return [one for one in every if one is not None]

    def _send_rows(self, shelf: Shelf) -> StateTee:
        return StateTee(
            shelf,
            self._session_id,
            self._read,
            self._node,
            NAMESPACE,
            self._target,
            free=self._no_record_to_send,
        )

    async def _no_record_to_send(self) -> None:
        await self._quiet.wait()

    async def _nothing_to_send(self) -> None:
        """Wait until no record and no artifact has to be sent."""
        while not self._quiet.is_set() or not self._artifacts.idle.is_set():
            await self._quiet.wait()
            await self._artifacts.idle.wait()

    def _follow_no_more(self) -> None:
        self._attached = False
        self._store.unsubscribe(self._on_event)
        self._store.unsubscribe_choices(self._on_choice)
        self._store.unsubscribe_channels(self._on_channels)
        if self._artifacts is not None:
            self._store.unsubscribe_artifacts(self._artifacts.note)
        if self._runs is not None:
            self._store.unsubscribe_runs(self._runs.note)
        if self._state is not None:
            self._store.unsubscribe_state(self._state.note)
        if self._conversations is not None:
            self._store.unsubscribe_conversation(self._conversations.note)
        self._hear_no_drives()

    def send_meta(self) -> None:
        """Queue the metadata that changed since it was last queued."""
        try:
            meta = _told_meta(self._store)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync: failed to read metadata")
            return
        changed = self._changed_meta(meta)
        if changed:
            body = {"session_id": self._session_id, "meta": changed}
            self._enqueue(("meta", body), "meta")

    def recheck(self) -> None:
        """Have the mirror asked what it holds, once there is a new connection."""
        self._enqueue(("missed", {}), "missed")

    def _changed_meta(self, meta: Mapping[str, Any]) -> dict[str, Any]:
        """What of ``meta`` differs from the metadata last sent; counts as sent."""
        meta = json_safe(dict(meta))
        meta.pop(SUCCESSOR_KEY, None)
        meta.pop(SOURCE_KEY, None)
        if meta.get("format_version") == FORMAT_VERSION:
            meta["format_version"] = _FORMAT_OF_MIRROR
        changed = {
            key: value
            for key, value in meta.items()
            if key not in self._meta or self._meta[key] != value
        }
        self._meta = meta
        return changed

    def finish(self) -> asyncio.Task | None:
        """Follow the store no longer, and return the pump.

        The pump ends once the mirror was sent all events, the last metadata, what the
        creatures keep, the artifacts and the sub-agent runs, and raises when the events
        cannot be read. A store finished before it closes is only read again for events
        the queue had no room for, and for runs the mirror lacks.
        """
        if self._attached:
            self._follow_no_more()
            if not self._store._closed:
                self._final = (
                    self._store.event_ends(),
                    _told_meta(self._store),
                    self._store.channel_ends(),
                )
                if self._runs is not None:
                    self._runs.closing(self._store)
                for rows in self._by_row:
                    rows.closing(self._store)
            # Behind the events that other threads handed to the loop.
            self._loop.call_soon_threadsafe(self._enqueue, ("end", {}), "end")
        return self._pump_task

    def detach(self) -> None:
        """Idempotently unsubscribe from the store and stop the outbound pump."""
        if self._attached:
            self._follow_no_more()
        self._stop_followers()
        if self._pump_task is not None and not self._pump_task.done():
            self._pump_task.cancel()

    def _stop_followers(self) -> None:
        for follower in filter(None, (self._artifacts, self._runs, *self._by_row)):
            follower.stop()

    def _on_event(self, key: str, data: dict) -> None:
        try:
            # Normalize unsupported values before the stricter wire packer sees them.
            payload = {
                "session_id": self._session_id,
                "key": key,
                "data": keep_event_order(json_safe(data)),
            }
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync: failed to serialise event %r", key)
            return
        # Append callbacks may run off-loop; queue access must return to its loop.
        try:
            self._loop.call_soon_threadsafe(self._enqueue, ("event", payload), key)
        except RuntimeError:  # pragma: no cover - loop closed during shutdown
            pass

    def _on_choice(self) -> None:
        """Send the shown branches and settings, before the events that come after."""
        with suppress(RuntimeError):  # The loop closed during shutdown.
            self._loop.call_soon_threadsafe(self._send_choices)

    def _send_choices(self) -> None:
        if not self._attached or self._store._closed:
            return
        choices = json_safe(_choices(self._store))
        changed = {k: v for k, v in choices.items() if v != self._meta.get(k)}
        if changed:
            self._meta |= changed
            body = {"session_id": self._session_id, "meta": changed}
            self._enqueue(("meta", body), "meta")

    def _on_channels(self) -> None:
        try:
            self._loop.call_soon_threadsafe(self._enqueue_channels)
        except RuntimeError:  # pragma: no cover - loop closed during shutdown
            pass

    def _enqueue_channels(self) -> None:
        """Queue one item for all channel messages written until it is sent."""
        if not self._channels_wait:
            self._channels_wait = True
            self._enqueue((CHANNEL_TYPE, {}), CHANNEL_TYPE)

    async def _ask_channels(self) -> dict[str, list[Any]] | None:
        _, marks = await held_channels(self._node, self._session_id, self._target)
        return marks

    async def _send_channel(self, message: dict[str, Any]) -> None:
        body = {"session_id": self._session_id, **json_safe(message)}
        await self._send(CHANNEL_TYPE, body)

    async def _send_channels(self) -> None:
        """Send the channel messages the mirror lacks, over a line that can ask it."""
        self._channels_wait = False
        if self._link is not None and not is_part(self._session_id):
            await self._channels.send_missed()

    def _enqueue(self, item: tuple[str, dict[str, Any]], key: str) -> None:
        """Enqueue a wire item on-loop.

        When the queue is full, every queued event is left to be read from the
        store instead, before any newer one, and queued metadata becomes one item.
        Metadata right behind metadata joins it.
        """
        self._quiet.clear()
        if item[0] == "meta" and self._last_queued is not None:
            self._last_queued["meta"] |= item[1]["meta"]
            return
        self._last_queued = item[1] if item[0] == "meta" else None
        if self._queue.full():
            logger.debug("session-sync: queue full at %r, reading the store", key)
            waiting = [self._queue.get_nowait() for _ in range(self._queue.qsize())]
            meta: dict[str, Any] = {}
            for _, body in (one for one in waiting if one[0] == "meta"):
                meta |= body["meta"]
            if meta:
                body = {"session_id": self._session_id, "meta": meta}
                self._queue.put_nowait(("meta", body))
            self._queue.put_nowait(("missed", {}))
            for end in (one for one in waiting if one[0] == "end"):
                self._queue.put_nowait(end)
            if item[0] == "event":
                return
        self._queue.put_nowait(item)

    async def _run_pump(self) -> None:
        """Pump until the end; what follows the records does not outlive it."""
        try:
            await self._pump()
        finally:
            self._stop_followers()

    async def _pump(self) -> None:
        while True:
            if self._queue.empty():
                self._quiet.set()
            wire_type, body = await self._queue.get()
            if body is self._last_queued:
                self._last_queued = None
            while True:
                try:
                    await self._send_item(wire_type, body)
                    break
                except LinkLostError:
                    await self._continue_over_new_link()
            if wire_type == "end":
                self._quiet.set()
                # A resume reads it from the copy, like the records.
                for rows in self._by_row:
                    self.rest_sent &= await rows.finish()
                self.records_sent.set()
                if self._artifacts is not None:
                    self.rest_sent &= await self._artifacts.finish()
                if self._runs is not None:
                    self.rest_sent &= await self._runs.finish()
                return

    async def _send_item(self, wire_type: str, body: dict[str, Any]) -> None:
        """Send one item of the queue; raises ``LinkLostError`` to be called again."""
        if self._link is not None and self._node.link != self._link:
            raise LinkLostError("what was sent before may not have arrived")
        if wire_type == "end":
            await self._send_end()
        elif wire_type in ("missed", CHANNEL_TYPE):
            try:
                if wire_type == "missed":
                    await self._send_missed()
                await self._send_channels()
            except LinkLostError:
                raise
            except Exception:
                logger.exception(
                    "session-sync: the mirror of %r misses earlier records",
                    self._session_id,
                )
        elif wire_type == "event":
            if self._was_read(body["key"]):
                return
            await self._send(wire_type, body)
            agent, seq = _split_key(body["key"])
            self._held[agent] = max(self._held.get(agent, 0), seq + 1)
        else:
            self._unconfirmed |= body["meta"]
            await self._send(wire_type, body)
            await self._confirm_meta()

    async def _confirm_meta(self) -> None:
        """Note that the metadata arrived, when the mirror answers after it."""
        if self._link is None:
            return
        try:
            await mirror_ends(self._node, self._session_id, target_node=self._target)
        except Exception as exc:
            logger.debug("session-sync: metadata not confirmed: %s", exc)
        else:
            self._unconfirmed = {}

    async def _continue_over_new_link(self) -> None:
        """Wait for a connection, then send what the last one did not bring over."""
        told = False
        while True:
            self._link = await self._node.linked()
            self._channels.forget()
            try:
                await self._find_held()
                if self._unconfirmed:
                    body = {"session_id": self._session_id, "meta": self._unconfirmed}
                    await self._send("meta", body)
                    await self._confirm_meta()
                await self._send_missed()
                await self._send_channels()
                return
            except LinkLostError:
                continue
            except Exception as exc:
                if self._store._closed and not Path(self._store.path).exists():
                    raise
                if not told:
                    logger.warning(
                        "session-sync: the mirror of %r waits: %s",
                        self._session_id,
                        exc,
                    )
                told = True
                await asyncio.sleep(1.0)

    async def _find_held(self) -> None:
        """Take from the mirror's answer what it holds, not from what was sent."""
        ends = await mirror_ends(self._node, self._session_id, target_node=self._target)
        if ends is None:
            held = dict(self._held_at_start)
        elif await self._read(lambda store: _continues(store, ends)):
            held = {name: count for name, (count, *_last) in ends.items()}
        else:
            logger.warning(
                "session-sync: the mirror of %r holds other events; it gets new ones only",
                self._session_id,
            )
            return
        self._held = held
        self._read_to = dict(held)

    async def _send_end(self) -> None:
        """Send what is left of a session that records no more."""
        if self._final is None:
            await self._send_missed()
            await self._send_channels()
            meta = await self._read(_told_meta)
        else:
            ends, meta, channel_ends = self._final
            if any(self._held.get(name, 0) < end for name, end in ends.items()):
                await self._send_missed()
            if self._channels.lacks(channel_ends):
                await self._send_channels()
        if self._last_meta is None:
            # A graph without members has no manifest; the mirror keeps the last.
            self._last_meta = {
                key: value
                for key, value in self._changed_meta(meta).items()
                if value is not None
            } | self._retirement(meta)
        await self._send_last_meta(self._last_meta)
        if self._link is None:
            return
        try:
            await mirror_ends(self._node, self._session_id, target_node=self._target)
        except Exception as exc:
            if self._node.link != self._link:
                raise LinkLostError("the end may not have arrived") from exc
            raise
        if self._node.link != self._link:
            raise LinkLostError("the end may not have arrived")

    async def send_rest(self, *, events: bool = True) -> None:
        """Send the mirror what it lacks of a session that no longer runs.

        The metadata and choices go apart from its end: the controller takes what was
        not changed in its copy since. Without ``events`` the file is behind the
        mirror, and only the end is sent.
        """
        if events:
            await self._send_missed()
        await self._send_channels()
        meta = await self._read(_told_meta)
        lifecycle = read_lifecycle(meta)
        ended = {}
        if reason := stop_reason(lifecycle):
            ended = {LIFECYCLE_KEY: lifecycle | {"live": False, "stop_reason": reason}}
        closing = self._retirement(meta) | ended
        apart = {SUCCESSOR_KEY, SOURCE_KEY, LIFECYCLE_KEY, *closing}
        kept = {key: value for key, value in meta.items() if key not in apart}
        await self._send_last_meta(closing, kept if events else {})
        if self._link is not None:
            await mirror_ends(self._node, self._session_id, target_node=self._target)
            self._quiet.set()
            try:
                # A row is in the file before it is sent, also where events are not.
                if not is_part(self._session_id):
                    self._state = self._send_rows(STATE)
                    self._drives = self._send_rows(DRIVES)
                    if CONVERSATIONS.takes(self._store):
                        self._conversations = self._send_rows(CONVERSATIONS)
                    for rows in self._by_row:
                        self.rest_sent &= await rows.finish()
                self.records_sent.set()
                self._artifacts = self._send_artifacts()
                self.rest_sent &= await self._artifacts.finish()
                if not is_part(self._session_id):
                    self._runs = self._send_runs()
                    self.rest_sent &= await self._runs.finish()
            finally:
                self._stop_followers()

    async def undo(self) -> None:
        """Give a mirror that is no longer fed its ``lifecycle_before`` back."""
        await self._send_last_meta({LIFECYCLE_KEY: self.lifecycle_before})
        await mirror_ends(self._node, self._session_id, target_node=self._target)

    async def _send_last_meta(
        self, meta: dict[str, Any], kept: Mapping[str, Any] | None = None
    ) -> None:
        if meta or kept:
            body = {"session_id": self._session_id, "meta": meta, "last": True}
            if kept:
                body[_KEPT] = json_safe(dict(kept))
            await self._send("meta", body)

    def _retirement(self, meta: Mapping[str, Any]) -> dict[str, Any]:
        """The metadata that closes a session another one continues.

        The successors are named by session, as the controller has its own files.
        """
        marker = meta.get(SUCCESSOR_KEY)
        if not isinstance(marker, Mapping):
            return {}
        closed = {
            key: meta.get(key) for key in ("conversation_open", "status", "last_active")
        }
        if marker.get("state") != "ready":
            return closed
        targets = [
            {
                "session_id": self._session_at(target["path"]),
                "conversation_id": target["conversation_id"],
            }
            for target in marker["targets"]
        ]
        if all(target["session_id"] for target in targets):
            closed[SUCCESSOR_KEY] = json_safe({**marker, "targets": targets})
        return closed

    def _was_read(self, key: str) -> bool:
        """Whether the event at ``key`` was already sent out of the store."""
        if key in self._late:
            self._late.discard(key)
            return False
        agent, seq = _split_key(key)
        return seq < self._read_to.get(agent, 0)

    async def _send_missed(self) -> None:
        """Send what the store holds beyond what the mirror got."""
        ends = await self._read(lambda store: store.event_ends())
        starts = await self._read(lambda store: store.own_starts())
        for agent, end in ends.items():
            # What a bud shares goes under the name it was recorded for.
            self._held[agent] = max(self._held.get(agent, 0), starts.get(agent, 0))
            while (start := self._held.get(agent, 0)) < end:
                seqs = list(range(start, min(start + _HISTORY_BATCH, end)))
                rows = await self._read(
                    lambda store: store.get_events_at_seqs(agent, seqs)
                )
                for seq in seqs:
                    key = f"{agent}:e{seq:06d}"
                    if seq in rows:
                        await self._send(
                            "event",
                            {
                                "session_id": self._session_id,
                                "key": key,
                                "data": keep_event_order(json_safe(rows[seq])),
                            },
                        )
                    else:
                        self._late.add(key)
                    self._held[agent] = self._read_to[agent] = seq + 1

    async def _read(self, read: Callable[[SessionStore], Any]) -> Any:
        """Run ``read`` off the loop on the store, or on its file once closed.

        The file is closed again before a cancelled read ends.
        """
        if not self._store._closed:
            try:
                return await self._store.run(read, self._store)
            except Exception:
                if not self._store._closed:
                    raise

        def from_file() -> Any:
            store = SessionStore.open_readonly(self._store.path)
            try:
                return read(store)
            finally:
                store.close(update_status=False)

        return await finish_owned(asyncio.to_thread(from_file))

    async def _send(self, wire_type: str, body: dict[str, Any]) -> None:
        """Deliver one item, retrying with bounded backoff until the link is up.

        A node that numbers its connections raises ``LinkLostError`` instead.
        """
        if self._link is not None:
            await self._node.notify_over(
                self._link,
                to_node=self._target,
                namespace=NAMESPACE,
                type=wire_type,
                body=body,
            )
            return
        failures = 0
        while True:
            try:
                await self._node.notify(
                    to_node=self._target,
                    namespace=NAMESPACE,
                    type=wire_type,
                    body=body,
                )
                return
            except Exception:  # pragma: no cover - depends on link
                failures += 1
                # Log one traceback, then summarize repeated link failures.
                if failures == 1:
                    logger.warning(
                        "session-sync: notify failed; will retry until link recovers",
                        extra={"event_key": body.get("key")},
                        exc_info=True,
                    )
                else:
                    logger.debug(
                        "session-sync: notify still failing (%d in a row)", failures
                    )
                await asyncio.sleep(min(0.01 * (2 ** min(failures, 7)), 1.0))


async def withdraw_session(
    node: LabNotifier,
    session_id: str,
    names: Collection[str],
    *,
    target_node: str = "_host",
) -> None:
    """Ask for the mirror of a deleted session to be deleted too.

    ``names`` are the only namespaces the session recorded.
    """
    try:
        await node.notify(
            to_node=target_node,
            namespace=NAMESPACE,
            type="withdraw",
            body={"session_id": session_id, "names": sorted(names)},
        )
    except Exception:  # pragma: no cover - depends on link
        logger.warning("session-sync: could not withdraw %r", session_id, exc_info=True)


async def mirror_ends(
    node: LabSender, session_id: str, *, target_node: str = "_host"
) -> dict[str, list[Any]] | None:
    """What this node's mirror of a session holds, once all sent before arrived.

    Per namespace, how many events, and the id and time of the last. None when the
    controller has no such mirror from this node. Raises when it does not answer.
    """
    answer = await _ask_mirror(node, "ends", session_id, target_node)
    return answer.get("ends")


async def _ask_mirror(
    node: LabSender,
    kind: str,
    session_id: str,
    target_node: str = "_host",
    **more: Any,
) -> dict[str, Any]:
    return await node.request(
        to_node=target_node,
        namespace=NAMESPACE,
        type=kind,
        body={"session_id": session_id, **more},
        timeout=_ANSWER_SECONDS,
    )


async def held_channels(
    node: LabSender, session_id: str, target_node: str = "_host"
) -> tuple[dict[str, list[Any]] | None, dict[str, list[Any]] | None]:
    """What this node's mirror of a session has of its events and of its channels.

    Per channel, how many messages, and the id and time of the last. None for the
    channels when the controller takes no channel messages.
    """
    how = {ASK_KEY: True}
    answer = await _ask_mirror(node, "ends", session_id, target_node, **how)
    return answer.get("ends"), answer.get(ASK_KEY)


async def send_channel_message(
    node: LabNotifier, session_id: str, channel: str, seq: int, message: Mapping
) -> None:
    """Send the mirror one channel message under the number it has there."""
    told = {"channel": channel, "seq": seq, "data": json_safe(dict(message))}
    body = {"session_id": session_id, **told}
    await node.notify(
        to_node="_host", namespace=NAMESPACE, type=CHANNEL_TYPE, body=body
    )


async def wanted_part(node: LabSender, session_id: str) -> dict[str, Any] | None:
    """What the controller wants of a session that it or another machine has now.

    None when this node has the session still, or never had it. Raises when that is
    not settled yet or the controller does not answer.
    """
    answer = await _ask_mirror(node, "ends", session_id)
    if answer.get("unsettled"):
        raise RuntimeError(f"the session {session_id!r} is being resumed elsewhere")
    return answer.get("part")


async def part_sent(node: LabSender, part_id: str) -> None:
    """Tell the controller that a part is complete; returns once that is saved there."""
    answer = await _ask_mirror(node, "part_done", part_id)
    if not answer.get("ok"):
        raise RuntimeError(f"the controller did not take the part {part_id!r}")


async def complete_mirror(
    node: Any,
    session_id: str,
    path: str | Path,
    *,
    session_at: SessionAt | None = None,
    records_sent: asyncio.Event | None = None,
) -> bool:
    """Bring the mirror of a session that no longer runs up to date from its file.

    A mirror that another machine continues is left alone. One that holds events the
    file does not, because this machine died before it wrote them, keeps its events
    and is told why the session ended. Text begun when the program ended becomes an
    event first. ``records_sent`` is set when only artifacts and
    sub-agent runs are still to come. False when some of those were not taken. Raises
    when the controller does not answer.
    """
    ends = await mirror_ends(node, session_id)
    if ends is None:
        return True
    store = await open_owned_store(SessionStore.open_readonly, path)
    try:
        whole = await store.run(_continues, store, ends)
        if whole and await store.run(cut_off_texts, store):
            await asyncio.to_thread(store.close, update_status=False)
            await finish_owned(asyncio.to_thread(_record_cut_off, path))
            store = await open_owned_store(SessionStore.open_readonly, path)
        if not whole:
            logger.warning(
                "session-sync: the file of %r lacks events its mirror has", session_id
            )
        held = {name: count for name, (count, *_last) in ends.items()}
        tee = SessionEventTee(session_id, store, node, held=held, session_at=session_at)
        if records_sent is not None:
            tee.records_sent = records_sent
        await tee.send_rest(events=whole)
        await mirror_ends(node, session_id)
        return tee.rest_sent
    finally:
        await asyncio.to_thread(store.close, update_status=False)


def _record_cut_off(path: str | Path) -> None:
    """Record in the file the text its program had begun; a failure loses only that."""
    try:
        store = SessionStore(path)
        try:
            record_cut_off_texts(store)
        finally:
            store.close(update_status=False)
    except Exception:
        logger.warning("session-sync: begun text not kept", exc_info=True)


async def announce_copy(
    node: LabNotifier,
    path: str | Path,
    *,
    session_id: str,
    changes: Mapping[str, Any],
) -> None:
    """Start a mirror ``session_id`` of the session file at ``path``.

    It gets the metadata of the file with ``changes``; :func:`complete_mirror`
    sends the events.
    """
    meta = await asyncio.to_thread(read_session_meta, path)
    meta.pop(SUCCESSOR_KEY, None)
    meta |= known_to_tell(meta, path) | dict(changes)
    body = {"session_id": session_id, "meta": json_safe(meta)}
    await node.notify(to_node="_host", namespace=NAMESPACE, type="meta", body=body)


def _told_meta(store: SessionStore) -> dict[str, Any]:
    """The metadata of a session, what is chosen for its creatures and what is known."""
    meta = store.load_meta()
    return meta | _choices(store) | known_to_tell(meta, store.path)


def _choices(store: SessionStore) -> dict[str, Any]:
    """Which branch each creature shows, its settings, what it asks the user, and who
    visits the session from outside."""
    return {
        _VIEWS_KEY: saved_branch_views(store),
        _SETTINGS_KEY: saved_settings(store),
        OPEN_QUESTIONS: store.open_questions_noted(),
        GUESTS: store.guests_noted(),
    }


def _last_event(store: SessionStore, name: str, end: int) -> list[Any]:
    """The id and time of the last of the ``end`` first events of ``name``."""
    event = store.get_events_at_seqs(name, [end - 1]).get(end - 1) or {}
    return [event.get("event_id"), event.get("ts")]


def _event_ends(store: SessionStore) -> dict[str, list[Any]]:
    """Per namespace, how many events the store has, and the id and time of the last."""
    return {
        name: [end, *_last_event(store, name, end)]
        for name, end in store.event_ends().items()
    }


def _continues(store: SessionStore, ends: Mapping[str, list[Any]]) -> bool:
    """Whether the store holds everything a mirror with these ``ends`` does."""
    return all(
        _last_event(store, name, end) == last for name, (end, *last) in ends.items()
    )


DEFAULT_MIRROR_MAX_OPEN_STORES = 64

# In the last message of a session whose program crashed: its metadata and choices.
_KEPT = "kept"
# Beside the metadata a tee sends: the branch shown of each creature, and its settings.
_VIEWS_KEY = "branch_views"
_SETTINGS_KEY = "creature_settings"

_TYPES = ("meta", "event", CHANNEL_TYPE, "withdraw", "ends", "part_done")

# In the mirror directory: the saved files that sessions are mirrored into.
SAVED_PATHS_FILE = "continued.json"


class SessionMirrorWriter:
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
        self._mirror_dir = Path(mirror_dir)
        # Whether a session runs on this computer, whose file the mirror leaves alone.
        self._is_here = is_here
        # How many seconds the clock of a worker is ahead.
        self._clock_ahead = clock_ahead
        self._stores: dict[str, SessionStore] = {}
        self._unused = Unused(self._rest_unused)
        # Saved files outside ``mirror_dir`` that a worker continues.
        self._saved_paths = PathList(self._mirror_dir / SAVED_PATHS_FILE)
        # Sessions deleted here, which nothing brings back but a new resume.
        self._deleted: set[str] = set()
        #: Hears the type of every event that a machine recorded in a session.
        self.on_event: Callable[[str, str], None] = _not_heard
        # Sessions being resumed, whose metadata does not name their worker yet.
        self._handed_to: dict[str, tuple[str, object]] = {}
        # The teams of sessions that have sent nothing yet.
        self._teams: dict[str, tuple[list[dict[str, str]], float | None]] = {}
        # Told of each part that is complete.
        self.on_part: Callable[[str], None] = lambda _part_id: None
        # Per session, the workers whose messages about it were refused.
        self._refused: set[tuple[str, str]] = set()
        self._max_open_stores = max(1, max_open_stores)
        # Per open store, the events that wait to be written, in order.
        self._waiting: WeakKeyDictionary[SessionStore, deque] = WeakKeyDictionary()
        # What came for mirrors that cannot be opened, as on a full disk.
        self._late = LateMessages(self.store_for)
        self._artifacts = ArtifactReceiver(
            lambda session_id: artifacts_folder(self.path_of(session_id)),
            self.store_for,
        )
        self._runs = RunReceiver(self.store_for)
        self._state = StateReceiver(self.store_for)
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    @property
    def folder(self) -> Path:
        """The folder of the mirrors, below that of the saved sessions."""
        return self._mirror_dir

    @property
    def parts_folder(self) -> Path:
        """The folder of what machines recorded of sessions that others have now."""
        return self._mirror_dir / PARTS_FOLDER

    def is_deleted(self, session_id: str) -> bool:
        """Whether a session was deleted here since this computer started."""
        return session_id in self._deleted

    def close(self) -> None:
        """Idempotently unregister and close every cached mirror store."""
        self._node.unregister_app_extension(NAMESPACE)
        self._late.stop()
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

    def _opens(self, session_id: str) -> bool:
        """Whether the mirror can be written now; else what comes for it has to wait."""
        if session_id in self._late:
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

    def _write_late(self, session_id: str, store: SessionStore) -> None:
        for kind, item in self._late.take(session_id):
            try:
                if kind == "meta":
                    self._apply_meta(session_id, *item)
                else:
                    _write_waiting(store, deque([item]))
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception(
                    "session-sync: late %s failed for %s", kind, session_id
                )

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

    def owner_of(self, session_id: str) -> str:
        """The node a session belongs to, empty when nobody has it."""
        if not _is_file_name(session_id):
            return ""
        if session_id in self._handed_to:
            return self._handed_to[session_id][0]
        if self._is_here(session_id):
            return "_host"
        return self._saved(session_id, "on_node")

    def title_of(self, session_id: str) -> str:
        """The name the user gave a session, empty when it has none here."""
        return self._saved(session_id, "name") if _is_file_name(session_id) else ""

    def ends_left_by(self, session_id: str, node: str) -> dict[str, int] | None:
        """What a session had when another machine took it from ``node``, if known."""
        if not _is_file_name(session_id):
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

    def _may_write(self, session_id: str, sender: str) -> bool:
        """Whether ``sender`` has the session, or is the first to send it."""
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

    def hand_over(self, session_id: str, node: str, *, by: object) -> None:
        """Take a session from ``node`` only, while ``by`` has it resumed there."""
        self._deleted.discard(session_id)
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

    def drop(self, session_ids: Iterable[str]) -> None:
        """Let go of the mirrors of sessions that are deleted, and take no more."""
        for session_id in session_ids:
            self._deleted.add(session_id)
            self._late.take(session_id)
            self.release(session_id)

    def take_again(self, session_ids: Iterable[str]) -> None:
        """Undo :meth:`drop` for sessions whose files could not be deleted."""
        self._deleted.difference_update(session_ids)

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

    async def note_team(
        self, session_id: str, members: list[dict[str, str]], at: float | None = None
    ) -> None:
        """Save the team that a session is in since ``at``, empty for none.

        A file that is not open is closed again, and one that is missing is not made:
        it gets its team with the first message of its worker.
        """
        is_open = session_id in self._stores
        if not is_open and not self.path_of(session_id).exists():
            self._teams[session_id] = members, at
            return
        self._teams.pop(session_id, None)
        store = self.store_for(session_id)
        if is_open:
            await store.run(name_team, store.meta, members, at)
            return
        # Without a pause, in which a message of the worker could begin to use it.
        try:
            name_team(store.meta, members, at)
        finally:
            self.release(session_id)

    def continue_in(self, session_id: str, path: str | Path) -> None:
        """Mirror ``session_id`` into the saved file at ``path`` from now on.

        Everything mirrored so far is flushed, and the file is opened again for
        the next event, so records another writer added meanwhile are kept.
        """
        self.release(session_id)
        self._deleted.discard(session_id)
        self._saved_paths.add(session_id, path)

    def path_of(self, session_id: str) -> Path:
        """The newest file of ``session_id``, which it is mirrored into."""
        if is_part(session_id):
            return self.parts_folder / f"{session_id}.kohakutr"
        saved = self._saved_paths.get(session_id)
        if saved is not None and (path := current_file(saved)).exists():
            return path
        return current_file(self._mirror_dir / f"{session_id}.kohakutr")

    def store_for(self, session_id: str) -> SessionStore:
        """Return the mirror store for ``session_id``, opening it lazily.

        Cache hits refresh insertion order so active stores avoid LRU eviction.
        Raises ``ValueError`` for a ``session_id`` that is not a file name.
        """
        if not _is_file_name(session_id):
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

    def _open(self, path: Path) -> SessionStore:
        """Open a mirror; one that could not be created leaves no file behind."""
        begins = path.is_relative_to(self._mirror_dir) and _holds_nothing(path)
        if begins:
            _delete_database(path)
        try:
            return SessionStore(str(path))
        except Exception:
            if begins:
                with suppress(OSError):
                    _delete_database(path)
            raise

    def _apply_meta(self, session_id: str, body: dict[str, Any], sender: str) -> None:
        """Initialise the mirror store's meta from the worker's snapshot.

        Worker metadata makes the mirror resumable. Per-key assignment preserves
        mirror-only annotations absent from the source snapshot.
        """
        meta = body.get("meta")
        if not isinstance(meta, dict):
            return None
        meta = {key: value for key, value in meta.items() if key not in _OWN_META}
        views, settings = meta.pop(_VIEWS_KEY, None), meta.pop(_SETTINGS_KEY, None)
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
            if isinstance(kept := body.get(_KEPT), dict):
                kept = {k: v for k, v in kept.items() if k not in _OWN_META}
                kept |= self._times_here(store, kept, sender)
                chosen = kept.pop(_VIEWS_KEY, None), kept.pop(_SETTINGS_KEY, None)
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

    def _is_from(self, session_id: Any, sender: str) -> bool:
        """Whether there is a mirror of ``session_id`` and it came from ``sender``.

        One that is being deleted counts as gone.
        """
        return (
            bool(sender)
            and _is_file_name(session_id)
            and session_id not in self._deleted
            and self.path_of(session_id).exists()
            and self.owner_of(session_id) == sender
        )

    async def _ends(
        self, session_id: str, sender: str, *, channels: bool = False
    ) -> dict[str, Any]:
        """Answer what the mirror holds to the worker it came from.

        A worker whose session another machine has now is told which part to send.
        """
        if session_id in self._late:
            # Raises while it cannot be opened: the worker asks again.
            self.store_for(session_id)
        if not self._is_from(session_id, sender):
            return {"ends": None, **self._parting(session_id, sender)}
        store = self.store_for(session_id)
        marks = {}
        if channels:
            marks[ASK_KEY] = await store.run(channel_marks, store)
        return {"ends": await store.run(_event_ends, store), **marks}

    async def _keep_channel(
        self, session_id: str, body: Mapping[str, Any], sender: str
    ) -> None:
        if not self._is_from(session_id, sender):
            return
        try:
            store = self.store_for(session_id)
            await store.run(keep_channel_message, store, body)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync mirror: channel message failed for %s", session_id
            )

    def _parting(self, session_id: str, sender: str) -> dict[str, Any]:
        if session_id in self._deleted or not self.path_of(session_id).exists():
            return {}
        if session_id in self._handed_to:
            return {"unsettled": True}
        part = part_from(session_id, self._meta_of(session_id, MACHINE_KEYS), sender)
        return {} if part is None else {"part": part}

    def _had(self, session_id: str, sender: str) -> bool:
        """Whether ``sender`` has, or once had, a session that is still here."""
        if session_id in self._deleted or not self.path_of(session_id).exists():
            return False
        return sender in workers_of(self._meta_of(session_id, MACHINE_KEYS))

    def _admits(self, part_id: str, body: Mapping[str, Any], sender: str) -> bool:
        """Whether there is a part, or ``body`` begins one that ``sender`` was asked for.

        Which session it belongs to is written down here and not taken from a worker.
        """
        if self.path_of(part_id).exists():
            return True
        said = body.get("meta") if isinstance(body.get("meta"), dict) else {}
        said = said.get(PART_KEY)
        session_id = said.get("session_id") if isinstance(said, dict) else None
        if not _is_file_name(session_id) or is_part(session_id):
            return False
        part = self._parting(session_id, sender).get("part")
        if part is None or part["id"] != part_id:
            return False
        self.store_for(part_id).meta.update({"on_node": sender, PART_KEY: part})
        return True

    async def _part_runs(
        self, msg: AppMessage, part_id: str, body: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Take the runs that a machine recorded of a session after another one had it.

        They are gathered in a part of their own, which begins with the first of them.
        The machine may have the session again by then.
        """
        session_id, sender = body.get("of"), msg.sender_node
        if not _is_file_name(session_id) or is_part(session_id):
            return {"runs": None, "kept": False}
        if session_id in self._handed_to:
            told = f"the session {session_id!r} is being resumed elsewhere"
            return {"error": {"kind": "unsettled", "message": told}}
        begun = self.path_of(part_id).exists()
        if not self._had(session_id, sender) or (
            begun and not self._is_from(part_id, sender)
        ):
            return {"runs": None, "kept": False}
        if msg.type == "runs":
            path = self.path_of(session_id)
            missing = await asyncio.to_thread(runs_missing, path, body)
            if not begun:
                return {"runs": missing}
            gathered = await self._runs.handle(msg.type, part_id, body)
            both = zip(missing, gathered["runs"])
            return {"runs": [HELD if HELD in one else MISSING for one in both]}
        if not begun:
            part = {"id": branch_of(part_id), "session_id": session_id}
            part["machine"] = sender
            self.store_for(part_id).meta.update({"on_node": sender, PART_KEY: part})
        return await self._runs.handle(msg.type, part_id, body)

    def _part_done(self, part_id: str, sender: str) -> dict[str, Any]:
        """Save that a part is complete, and tell of it. One that is gone was taken."""
        if not is_part(part_id):
            return {"ok": False}
        if self._is_from(part_id, sender):
            store = self.store_for(part_id)
            store.meta[COMPLETE_KEY] = True
            store.checkpoint()
            self.release(part_id)
            self.on_part(part_id)
        return {"ok": True}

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
                _delete_database(file)
            shutil.rmtree(artifacts_folder(path), ignore_errors=True)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync mirror: withdraw failed for %s", session_id)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any] | None:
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
        if not _is_file_name(session_id):
            logger.warning(
                "session-sync mirror: %s from %r refused, bad session id %r",
                msg.type,
                msg.sender_node,
                session_id,
            )
            return None
        if msg.type in ("meta", "event") and not self._may_write(
            session_id, msg.sender_node
        ):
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
            elif gone or self._opens(session_id):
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
        key = body.get("key")
        data = event_in_order(body.get("data") or {})
        if not isinstance(key, str):
            return None
        try:
            agent = _agent_from_key(key)
            event_type = data.get("type", "")
            # SessionStore re-stamps the event type; preserve all other payload data.
            payload = {k: v for k, v in data.items() if k not in ("type",)}
            if not self._opens(session_id):
                self._late.keep(session_id, "event", (agent, event_type, payload))
                self.on_event(session_id, event_type)
                return None
            store = self.store_for(session_id)
            waiting = self._waiting.setdefault(store, deque())
            waiting.append((agent, event_type, payload))
            await store.run(_write_waiting, store, waiting)
            # Stamp origin only after persistence; the first stamp wins.
            if msg.sender_node:
                store.meta.setdefault("on_node", msg.sender_node)
            self.on_event(session_id, event_type)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync mirror: append failed for %s/%s", session_id, key
            )
        return None


def _not_heard(_session_id: str, _event_type: str) -> None:
    """Nobody listens to the sessions of other machines."""


def _holds_nothing(path: Path) -> bool:
    """Whether there is no session file, or an empty one that a full disk left."""
    wal = path.with_name(path.name + "-wal")
    return not any(one.exists() and one.stat().st_size for one in (path, wal))


def _delete_database(path: Path) -> None:
    for ending in ("", "-wal", "-shm"):
        path.with_name(path.name + ending).unlink(missing_ok=True)


def _write_waiting(store: SessionStore, waiting: deque) -> None:
    """Write what waits, up to a limit; every waiting event has a call of its own."""
    count = min(len(waiting), _WRITE_BATCH)
    if count:
        events = [waiting.popleft() for _ in range(count)]
        store.append_together(events)
        keep_from_events(store, [{**data, "type": kind} for _, kind, data in events])


def _is_file_name(session_id: Any) -> bool:
    """Whether a session id is one plain file name, without any path in it."""
    return (
        isinstance(session_id, str)
        and session_id.strip() not in ("", ".", "..")
        and all(char >= " " for char in session_id)
        and not set(session_id) & set("/\\:")
    )


def _split_key(key: str) -> tuple[str, int]:
    """The namespace and sequence number of an event key."""
    agent, _, seq = key.rpartition(":e")
    return agent, int(seq)


def _agent_from_key(key: str) -> str:
    """Extract the agent namespace from a ``<agent>:e<seq>`` event key."""
    return key.rpartition(":e")[0] or "unknown"


__all__ = [
    "NAMESPACE",
    "SESSION_ENDED",
    "SessionEventTee",
    "SessionMirrorWriter",
    "announce_copy",
    "complete_mirror",
    "held_channels",
    "mirror_ends",
    "part_sent",
    "send_channel_message",
    "wanted_part",
    "withdraw_session",
]
