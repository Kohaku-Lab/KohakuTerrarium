"""Send what a session records to the mirror that the host keeps of it.

The machine that runs a session is its only writer. The events pass through one
queue, in order, and the mirror is eventually as new as the session.
"""

import asyncio
from collections.abc import Callable, Mapping
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.client import LinkLostError
from kohakuterrarium.laboratory.protocols import LabLink, LabNotifier
from kohakuterrarium.llm.media.stored import artifacts_folder
from kohakuterrarium.session.artifact_sync.send import ArtifactTee
from kohakuterrarium.session.drives.changes import Written, watch_rows
from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.machines.parts import is_part
from kohakuterrarium.session.mirror.channel_sync import CHANNEL_TYPE, ChannelTee
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.repair.mark import SOURCE_KEY
from kohakuterrarium.session.run_state import LIFECYCLE_KEY, read_lifecycle, stop_reason
from kohakuterrarium.session.run_sync.send import RunTee
from kohakuterrarium.session.state_sync.send import EVERY, StateTee
from kohakuterrarium.session.state_sync.shelves import (
    CONVERSATIONS,
    DRIVES,
    STATE,
    Shelf,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import finish_owned
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.session.store.records.conversation.key_order import (
    keep_event_order,
)
from kohakuterrarium.session.sync.ask import held_channels, mirror_ends
from kohakuterrarium.session.sync.wire import (
    KEPT,
    NAMESPACE,
    choices_of,
    continues,
    split_key,
    told_meta,
)
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A controller that does not know format 4 gives its mirror the format named here. The
# events are written alike in both.
_FORMAT_OF_MIRROR = 3

# Events read from the store at once when the mirror is brought up to date.
_HISTORY_BATCH = 256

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
            meta = told_meta(self._store)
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
                    told_meta(self._store),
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
        choices = json_safe(choices_of(self._store))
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
            agent, seq = split_key(body["key"])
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
        elif await self._read(lambda store: continues(store, ends)):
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
            meta = await self._read(told_meta)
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
        meta = await self._read(told_meta)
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
                body[KEPT] = json_safe(dict(kept))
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
        agent, seq = split_key(key)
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


__all__ = ["SessionAt", "SessionEventTee"]
