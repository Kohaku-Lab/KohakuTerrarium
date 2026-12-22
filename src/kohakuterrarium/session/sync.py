"""Mirror worker-owned session events to controller-local stores.

Each worker remains the authoritative single writer. Events for a session pass
through one outbound queue, preserving order while the controller mirror stays
eventually consistent for local Studio reads.
"""

import asyncio
import base64
import json
import os
from collections.abc import Callable, Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.laboratory.protocols import LabNotifier, LabRegistrar
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NAMESPACE = "terrarium.session.sync"

# Events read from the store at once when the mirror is brought up to date.
_HISTORY_BATCH = 256


class SessionEventTee:
    """Forwards :class:`SessionStore` events to the controller.

    ``attach`` and ``detach`` are idempotent. Store callbacks enqueue work
    synchronously, while an asynchronous pump sends ordered notifications.
    Transient notification failures retain and retry the current event, and
    events the queue has no room for are read from the store later.

    ``held`` is how many events of each namespace the mirror already has; the
    rest is sent first. None means it has everything recorded so far.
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
    ) -> None:
        self._session_id = session_id
        self._store = store
        self._node = lab_node
        self._target = target_node
        # Construction can occur outside a running loop; resolve it on attach.
        self._loop = loop
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=1024)
        self._pump_task: asyncio.Task | None = None
        self._attached = False
        # The metadata as last queued for the mirror.
        self._meta: dict[str, Any] = {}
        # Per namespace, the sequence after the last event the mirror got.
        self._held = store.event_ends() if held is None else dict(held)
        # Whether the store holds events the mirror lacks from the start.
        self._behind = held is not None
        # Per namespace, where reading from the store ended, and what it lacked.
        self._read_to: dict[str, int] = {}
        self._late: set[str] = set()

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
        self._pump_task = self._loop.create_task(self._pump())
        self._attached = True

    def send_meta(self) -> None:
        """Queue the metadata that changed since it was last queued."""
        try:
            meta = _json_safe(dict(self._store.load_meta()))
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync: failed to read metadata")
            return
        changed = {
            key: value
            for key, value in meta.items()
            if key not in self._meta or self._meta[key] != value
        }
        if changed:
            self._meta = meta
            body = {"session_id": self._session_id, "meta": changed}
            self._enqueue(("meta", body), "meta")

    def detach(self) -> None:
        """Idempotently unsubscribe from the store and stop the outbound pump."""
        if not self._attached:
            return
        self._store.unsubscribe(self._on_event)
        if self._pump_task is not None and not self._pump_task.done():
            self._pump_task.cancel()
        self._attached = False

    def _on_event(self, key: str, data: dict) -> None:
        try:
            # Normalize unsupported values before the stricter wire packer sees them.
            payload = {
                "session_id": self._session_id,
                "key": key,
                "data": _json_safe(data),
            }
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync: failed to serialise event %r", key)
            return
        # Append callbacks may run off-loop; queue access must return to its loop.
        try:
            self._loop.call_soon_threadsafe(self._enqueue, ("event", payload), key)
        except RuntimeError:  # pragma: no cover - loop closed during shutdown
            pass

    def _enqueue(self, item: tuple[str, dict[str, Any]], key: str) -> None:
        """Enqueue a wire item on-loop.

        When the queue is full, every queued event is left to be read from the
        store instead, before any newer one.
        """
        if self._queue.full():
            logger.debug("session-sync: queue full at %r, reading the store", key)
            waiting = [self._queue.get_nowait() for _ in range(self._queue.qsize())]
            for kept in (one for one in waiting if one[0] == "meta"):
                self._queue.put_nowait(kept)
            self._queue.put_nowait(("missed", {}))
            if item[0] == "event":
                return
        self._queue.put_nowait(item)

    async def _pump(self) -> None:
        while True:
            wire_type, body = await self._queue.get()
            if wire_type == "missed":
                try:
                    await self._send_missed()
                except Exception:
                    logger.exception(
                        "session-sync: the mirror of %r misses earlier events",
                        self._session_id,
                    )
            elif wire_type == "event":
                if self._was_read(body["key"]):
                    continue
                await self._send(wire_type, body)
                agent, seq = _split_key(body["key"])
                self._held[agent] = max(self._held.get(agent, 0), seq + 1)
            else:
                await self._send(wire_type, body)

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
        for agent, end in ends.items():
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
                                "data": _json_safe(rows[seq]),
                            },
                        )
                    else:
                        self._late.add(key)
                    self._held[agent] = self._read_to[agent] = seq + 1

    async def _read(self, read: Callable[[SessionStore], Any]) -> Any:
        """Run ``read`` off the loop on the store, or on its file once closed."""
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

        return await asyncio.to_thread(from_file)

    async def _send(self, wire_type: str, body: dict[str, Any]) -> None:
        """Deliver one item, retrying with bounded backoff until the link is up."""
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


DEFAULT_MIRROR_MAX_OPEN_STORES = 64

# In the mirror directory: the saved files that sessions are mirrored into.
_SAVED_PATHS_FILE = "continued.json"


class SessionMirrorWriter:
    """Subscribes to ``terrarium.session.sync`` events and writes a mirror.

    Install one per controller.  On each inbound ``event`` the writer
    opens (or reuses) a SessionStore at ``mirror_dir / <session_id>.kohakutr``
    and appends the event with the same agent / data the worker
    recorded.

    Mirror writes are best-effort because the worker store remains authoritative.
    Open stores are bounded by an insertion-ordered LRU to prevent unbounded
    SQLite and FTS handles.
    """

    def __init__(
        self,
        lab_node: LabRegistrar,
        mirror_dir: str | Path,
        *,
        max_open_stores: int = DEFAULT_MIRROR_MAX_OPEN_STORES,
    ) -> None:
        self._node = lab_node
        self._mirror_dir = Path(mirror_dir)
        self._mirror_dir.mkdir(parents=True, exist_ok=True)
        self._stores: dict[str, SessionStore] = {}
        # Saved files outside ``mirror_dir`` that a worker continues.
        self._saved_paths = self._load_saved_paths()
        self._max_open_stores = max(1, max_open_stores)
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def close(self) -> None:
        """Idempotently unregister and close every cached mirror store."""
        self._node.unregister_app_extension(NAMESPACE)
        for store in self._stores.values():
            try:
                store.close()
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception("session-sync: failed to close mirror store")
        self._stores.clear()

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

    def continue_in(self, session_id: str, path: str | Path) -> None:
        """Mirror ``session_id`` into the saved file at ``path`` from now on.

        Everything mirrored so far is flushed, and the file is opened again for
        the next event, so records another writer added meanwhile are kept.
        """
        store = self._stores.pop(session_id, None)
        if store is not None:
            try:
                store.close(update_status=False)
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception(
                    "session-sync: failed to close mirror store %r", session_id
                )
        saved = Path(path).absolute()
        if self._saved_paths.get(session_id) != saved:
            self._saved_paths[session_id] = saved
            self._write_saved_paths()

    def _load_saved_paths(self) -> dict[str, Path]:
        """Read which saved files are continued, leaving out files that are gone."""
        try:
            raw = (self._mirror_dir / _SAVED_PATHS_FILE).read_text(encoding="utf-8")
            saved = {str(sid): Path(path) for sid, path in json.loads(raw).items()}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError, AttributeError):
            logger.warning("session-sync: list of saved files unread", exc_info=True)
            return {}
        return {sid: path for sid, path in saved.items() if path.exists()}

    def _write_saved_paths(self) -> None:
        target = self._mirror_dir / _SAVED_PATHS_FILE
        fresh = target.with_name(f"{target.name}.new")
        try:
            fresh.write_text(
                json.dumps({sid: str(p) for sid, p in self._saved_paths.items()}),
                encoding="utf-8",
            )
            os.replace(fresh, target)
        except OSError:
            logger.warning("session-sync: list of saved files unwritten", exc_info=True)

    def store_for(self, session_id: str) -> SessionStore:
        """Return the mirror store for ``session_id``, opening it lazily.

        Cache hits refresh insertion order so active stores avoid LRU eviction.
        Raises ``ValueError`` for a ``session_id`` that is not a file name.
        """
        if not _is_file_name(session_id):
            raise ValueError(f"not a session id: {session_id!r}")
        existing = self._stores.pop(session_id, None)
        if existing is not None:
            self._stores[session_id] = existing  # Refresh insertion order.
            return existing
        while len(self._stores) >= self._max_open_stores:
            oldest_id, oldest_store = next(iter(self._stores.items()))
            self._stores.pop(oldest_id, None)
            try:
                oldest_store.close()
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception(
                    "session-sync: failed to close evicted mirror store %r",
                    oldest_id,
                )
        path = self._saved_paths.get(session_id)
        if path is None or not path.exists():
            path = self._mirror_dir / f"{session_id}.kohakutr"
        store = SessionStore(str(path))
        self._stores[session_id] = store
        return store

    def _apply_meta(self, session_id: str, body: dict[str, Any], sender: str) -> None:
        """Initialise the mirror store's meta from the worker's snapshot.

        Worker metadata makes the mirror resumable. Per-key assignment preserves
        mirror-only annotations absent from the source snapshot. Which worker
        the mirror belongs to is never taken from the snapshot.
        """
        meta = body.get("meta")
        if not isinstance(meta, dict):
            return None
        meta = {key: value for key, value in meta.items() if key != "on_node"}
        try:
            store = self.store_for(session_id)
            if sender and session_id not in self._saved_paths:
                store.meta.setdefault("on_node", sender)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync mirror: store_for failed for %s", session_id)
            return None
        # Isolate key failures so one oversized value cannot block resumable fields.
        for key, value in meta.items():
            try:
                store.meta[key] = value
            except Exception:  # pragma: no cover - mirroring must not affect the source
                logger.exception(
                    "session-sync mirror: meta key %r write failed for %s",
                    key,
                    session_id,
                )
        return None

    def _withdraw(self, session_id: str, body: dict[str, Any], sender: str) -> None:
        """Delete the mirror of a session that its worker deleted.

        A saved file, a mirror that did not come from ``sender``, and one that
        holds anyone else's events stay.
        """
        names = body.get("names")
        if not isinstance(names, list):
            return
        path = self._mirror_dir / f"{session_id}.kohakutr"
        if session_id in self._saved_paths or not path.exists():
            return
        try:
            store = self.store_for(session_id)
            home = store.meta.get("on_node")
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
            store.close(update_status=False)
            for ending in ("", "-wal", "-shm"):
                path.with_name(path.name + ending).unlink(missing_ok=True)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception("session-sync mirror: withdraw failed for %s", session_id)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any] | None:
        body = msg.body or {}
        if msg.type not in ("meta", "event", "withdraw"):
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
        if msg.type == "meta":
            return self._apply_meta(session_id, body, msg.sender_node)
        if msg.type == "withdraw":
            return self._withdraw(session_id, body, msg.sender_node)
        key = body.get("key")
        data = body.get("data") or {}
        if not isinstance(key, str):
            return None
        try:
            agent = _agent_from_key(key)
            store = self.store_for(session_id)
            event_type = data.get("type", "")
            # SessionStore re-stamps the event type; preserve all other payload data.
            payload = {k: v for k, v in data.items() if k not in ("type",)}
            await store.run(store.append_event, agent, event_type, payload)
            # Stamp origin only after persistence; the first stamp wins.
            if msg.sender_node:
                store.meta.setdefault("on_node", msg.sender_node)
        except Exception:  # pragma: no cover - mirroring must not affect the source
            logger.exception(
                "session-sync mirror: append failed for %s/%s", session_id, key
            )
        return None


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


def _json_safe(value: Any) -> Any:
    """Recursively coerce values into wire-safe JSON-compatible forms.

    Bytes use base64 markers, while unsupported objects fall back to ``repr``.
    """
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, bytes):
        return {"__bytes_b64__": base64.b64encode(value).decode("ascii")}
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    try:
        json.dumps(value)
        return value
    except TypeError:
        return repr(value)


__all__ = [
    "NAMESPACE",
    "SessionEventTee",
    "SessionMirrorWriter",
    "withdraw_session",
]
