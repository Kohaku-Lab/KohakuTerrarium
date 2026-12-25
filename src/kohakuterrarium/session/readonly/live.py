"""Whole-log reads of an open store that leave its worker free between slices."""

import asyncio
import time
from bisect import bisect_left
from collections.abc import Callable, Iterator
from functools import cached_property
from typing import Any, TypeVar

from kohakuterrarium.session.errors import EventRowsRemovedError, SessionViewClosedError
from kohakuterrarium.session.moved import followed_meta
from kohakuterrarium.session.store.events.discovery import discover_namespaces
from kohakuterrarium.session.store.events.read import EventReadMixin
from kohakuterrarium.session.store.events.tally import TurnTally, usage_among
from kohakuterrarium.session.vault.io import (
    FIRST_READ_CHUNK,
    READ_CHUNK,
    key_text,
    read_prefix,
    read_values,
    scan_keys,
)

_T = TypeVar("_T")

# How long one queued read keeps the store's worker.
SLICE_SECONDS = 0.02
# Sorts after every key of a prefix: UTF-8 text never contains this byte.
_AFTER = b"\xff"
# State keys that record which version of a conversation is chosen.
_CHOSEN = ":branch_view"


class LiveReadView(EventReadMixin):
    """An open store as it was at one moment, for a reader on another thread.

    Construction runs on the store's worker and fixes the metadata, the turn
    rollups, the chosen branches, and which event rows exist. The payloads of
    those rows, which are never rewritten, are then read in short slices, so
    work queued on the store meanwhile runs between slices. What was used is
    that of the moment it is asked for.
    """

    def __init__(self, store: Any) -> None:
        self._store = store
        self.path = store.path
        self.unsaved_since = store.unsaved_since
        self._keys = scan_keys(store.events)
        # The keys of the buds, whose history begins with rows of another name.
        self._inherited = {
            bud: scan_keys(store.events, f"{bud}:e") for bud in store.own_starts()
        }
        self._meta = dict(read_prefix(store.meta, what="meta key"))
        self._rollups = list(read_prefix(store.turn_rollup, what="turn rollup row"))
        chosen = [k for k in scan_keys(store.state) if key_text(k).endswith(_CHOSEN)]
        self.state = {
            key_text(key): value
            for key, value in read_values(store.state, chosen, what="branch view")
        }

    def load_meta(self) -> dict[str, Any]:
        """Session metadata, with every event namespace listed as an agent."""
        meta = {key_text(key): value for key, value in self._meta.items()}
        known = list(meta.get("agents") or [])
        found = self.discover_agents_from_events()
        meta["agents"] = known + [name for name in found if name not in known]
        return followed_meta(meta)

    def list_turn_rollups(self, agent: str) -> list[dict]:
        """Rollup rows of an agent, ordered by ``turn_index``."""
        prefix = f"{agent}:turn:"
        return [
            dict(row)
            for key, row in self._rollups
            if isinstance(row, dict) and key_text(key).startswith(prefix)
        ]

    @cached_property
    def _names(self) -> list[str]:
        return [key_text(key) for key in self._keys]

    def event_namespaces(self) -> list[str]:
        """Every namespace that had recorded events at that moment, in key order."""
        return discover_namespaces(self._names)

    @cached_property
    def _sorted_keys(self) -> list[bytes]:
        return [k if isinstance(k, bytes) else k.encode("utf-8") for k in self._keys]

    def _event_rows(
        self, agent: str, since_event_id: int | None = None, *, strict: bool = False
    ) -> Iterator[tuple[Any, dict]]:
        """Rows of an agent in key order; ``strict`` reads are the store's own."""
        if strict:
            raise NotImplementedError("strict event reads run on the store itself")
        prefix = f"{agent}:e".encode("utf-8")
        if agent in self._inherited:
            keys = self._inherited[agent]
            yield from self._newer(self._read(keys, 0, len(keys)), since_event_id)
            return
        at = bisect_left(self._sorted_keys, prefix)
        end = bisect_left(self._sorted_keys, prefix + _AFTER)
        yield from self._newer(self._read(self._keys, at, end), since_event_id)

    @staticmethod
    def _newer(
        rows: Iterator[tuple[Any, dict]], since_event_id: int | None
    ) -> Iterator[tuple[Any, dict]]:
        for key, event in rows:
            if since_event_id is not None:
                eid = event.get("event_id") if isinstance(event, dict) else None
                if not isinstance(eid, int) or eid <= since_event_id:
                    continue
            yield key, event

    def usage_events(self, agent: str) -> tuple[list[dict], TurnTally]:
        """The events that say what ``agent`` used so far, and what its turns did."""
        kept = self._on_worker(self._store.kept_usage, agent)
        if kept is None:
            return usage_among(self.get_events(agent))
        keys, tally = kept
        return [event for _, event in self._read(keys, 0, len(keys))], tally

    def _on_worker(self, fn: Callable[..., _T], /, *args: Any) -> _T:
        """What ``fn`` returns on the store's worker."""
        try:
            queued = self._store.submit(fn, *args)
        except RuntimeError as exc:
            raise SessionViewClosedError(str(exc)) from exc
        return queued.result()

    def _read(self, keys: list[Any], at: int, end: int) -> Iterator[tuple[Any, Any]]:
        """The rows of ``keys`` from ``at`` to ``end``, slice by slice."""
        # The first slice is one small chunk, for a reader that stops early.
        stop = min(at + FIRST_READ_CHUNK, end)
        while at < end:
            rows, at = self._on_worker(self._read_slice, keys, at, stop)
            stop = end
            yield from rows

    def _read_slice(
        self, wanted: list[Any], at: int, end: int
    ) -> tuple[list[tuple[Any, Any]], int]:
        """Rows from position ``at``, and where the next slice starts (blocking)."""
        until = time.monotonic() + SLICE_SECONDS
        rows: list[tuple[Any, Any]] = []
        while at < end:
            keys = wanted[at : min(at + READ_CHUNK, end)]
            unreadable: list[Any] = []
            found = list(
                read_values(
                    self._store.events, keys, what="event", unreadable=unreadable
                )
            )
            if len(found) + len(unreadable) != len(keys):
                raise EventRowsRemovedError("event rows were removed during a read")
            rows += found
            at += len(keys)
            if time.monotonic() >= until:
                break
        return rows, at


async def read_beside(store: Any, fn: Callable[..., _T], /, *args: Any) -> _T:
    """Run ``fn(view, *args)`` on a worker thread over a view of an open store.

    Should rows of the view be removed before they are read, ``fn`` runs on
    the store itself, as one queued operation.
    """
    view = await store.run(LiveReadView, store)
    try:
        return await asyncio.to_thread(fn, view, *args)
    except EventRowsRemovedError:
        return await store.run(fn, store, *args)
