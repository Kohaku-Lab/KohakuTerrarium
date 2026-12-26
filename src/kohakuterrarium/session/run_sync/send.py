"""The worker's end: send the sub-agent runs that the controller's copy lacks."""

import asyncio
import base64
import hashlib
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any, NamedTuple

from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.laboratory.delivery.pace import last_to
from kohakuterrarium.session.following import (
    FIRST_RETRY_SECONDS,
    Follower,
    NotTakenError,
)
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.run_sync.marks import HELD, end_of, mark
from kohakuterrarium.session.state_sync.values import digest, to_text
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.run_facts import RunKey, line_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_RUNS_PER_QUESTION = 200
# About so much text goes in one part of a conversation, and so many rows are read at once.
_TEXT_BYTES = 4 * 1024 * 1024
_ROWS_AT_ONCE = 64
# After this many tries in a row a run is left for the next comparison.
_TRIES = 3

Read = Callable[[Callable[[SessionStore], Any]], Awaitable[Any]]


async def _at_once() -> None:
    """Wait for nothing."""


class RunTee(Follower):
    """Sends each ended sub-agent run of a session to the controller's copy.

    ``read`` calls a function with the session's store. Before each piece ``free`` is
    waited for, so that everything else goes first, and the newest run is the first of
    them. A run whose number the copy has for another one goes there too, unless
    ``only_new``. ``of`` is the session whose runs these are, when the controller has
    given that to another machine meanwhile.
    """

    def __init__(
        self,
        session_id: str,
        read: Read,
        node: Any,
        namespace: str,
        target: str,
        *,
        free: Callable[[], Awaitable[None]] = _at_once,
        only_new: bool = False,
        of: str = "",
    ) -> None:
        self._read = read
        self._free = free
        self._only_new = only_new
        self._of = {"of": of} if of else {}
        self._at_close: dict[RunKey, _Run] | None = None
        self._last = last_to(node, target)
        super().__init__(session_id, node, namespace, target, what="sub-agent runs")

    def closing(self, store: SessionStore) -> None:
        """Note the runs of a store that closes.

        Its file is only opened again for rows that the controller lacks.
        """
        self._at_close = _ended(store, named=None, all_=True)

    async def _bring(self, named: set[RunKey] | None) -> bool:
        await self._free()
        if (runs := self._at_close) is None:
            runs = await self._from_store(
                partial(_ended, named=named, all_=self._ending), nothing={}
            )
        keys = sorted(runs, key=lambda key: runs[key].meta.get("ts") or 0, reverse=True)
        done = True
        for start in range(0, len(keys), _RUNS_PER_QUESTION):
            some = [runs[key] for key in keys[start : start + _RUNS_PER_QUESTION]]
            marks = [[*run.key, *mark(run.meta), line_of(run.meta)] for run in some]
            how = {"only_new": self._only_new, **self._of}
            answer = await self._ask("runs", runs=marks, **how)
            if answer["runs"] is None:
                raise NotTakenError(self._session_id)
            for run, standing, end in zip(some, answer["runs"], answer["ends"]):
                # A copy may have more than the file here, which was made without it.
                rest = end if run.end[0] >= end[0] and run.end != end else None
                if standing != HELD or rest is not None and not self._only_new:
                    done &= await self._send_or_leave(run.key, rest)
        return done

    async def _from_store(
        self, read: Callable[[SessionStore], Any], nothing: Any
    ) -> Any:
        """What ``read`` finds, ``nothing`` in a file that is gone or damaged."""
        try:
            return await self._read(read)
        except Exception as exc:
            logger.warning(
                "sub-agent runs not readable",
                session_id=self._session_id,
                error=str(exc),
            )
            return nothing

    async def _send_or_leave(self, key: RunKey, end: list[Any] | None) -> bool:
        """Whether the controller has the run, with the rows behind ``end``, if any."""
        for left in reversed(range(_TRIES)):
            try:
                if await self._send_run(key, end):
                    return True
            except RequestFailedError as exc:
                logger.debug("run not taken", run=key.prefix, error=str(exc))
            if left:
                await asyncio.sleep(FIRST_RETRY_SECONDS)
        logger.warning(
            "sub-agent run not in the controller's copy",
            session_id=self._session_id,
            run=key.prefix,
        )
        return False

    async def _send_run(self, key: RunKey, end: list[Any] | None) -> bool:
        """Send what the controller lacks of one run; whether it was kept."""
        # A copy that gets the runs alone may not have the creature they begin with.
        whole = bool(self._of) or self._only_new
        since = 0
        while True:
            read = partial(_rows, key=key, end=end, since=since, whole=whole)
            meta, text, since = await self._from_store(read, nothing=(None, None, 0))
            if meta is None:
                return True
            about = {"run": list(key), **self._of}
            if since:
                last = {"more": True}
            else:
                last = {"meta": json_safe(meta)}
            if text is None:
                return (await self._ask("run_piece", **about, **last))["kept"]
            if not await self._send_rows(text, about, last):
                return False
            if not since:
                return True
            end = None

    async def _send_rows(
        self, text: bytes, about: dict[str, Any], last: dict[str, Any]
    ) -> bool:
        """Send some rows from where the controller has them; ``last`` goes with their
        end, so that no reader sees half a run."""
        digest = await asyncio.to_thread(hashlib.sha256, text)
        about = {**about, "size": len(text), "sha256": digest.hexdigest()}

        async def send(room: int) -> tuple[int, dict[str, Any]]:
            data = text[at : at + room]
            body = {**about, "offset": at, "data": base64.b64encode(data).decode()}
            if at + len(data) == len(text):
                body |= last
            return len(data), await self._ask("run_piece", **body)

        at = 0
        while True:
            await self._free()
            link = getattr(self._node, "link", None)
            answer = await self._last.send(link, send)
            if "kept" in answer:
                return answer["kept"]
            at = answer["held"]


class _Run(NamedTuple):
    """A run that is over, and the end of its conversation."""

    key: RunKey
    meta: dict[str, Any]
    end: list[Any]


def _ended(
    store: SessionStore, *, named: set[RunKey] | None, all_: bool
) -> dict[RunKey, _Run]:
    """The ``named`` runs, or every one, without those that go on.

    With ``all_`` the session has ended, and so has each of its runs.
    """
    metas = store.subagent_metas(store.subagent_keys() if named is None else named)
    return {
        key: _Run(key, meta, end_of(store, line_of(meta)))
        for key, meta in metas.items()
        if isinstance(meta, dict) and (all_ or meta.get("status") != "running")
    }


def _rows(
    store: SessionStore,
    *,
    key: RunKey,
    end: list[Any] | None,
    since: int,
    whole: bool,
) -> tuple[dict[str, Any] | None, bytes | None, int]:
    """The metadata of a run, the text of some of its rows, and the number of the last
    of them when more follow, else 0.

    They are those behind ``since``, or behind the ``end`` that the copy has, when that
    is one here too. With ``whole`` none refers to a creature.
    """
    meta = store.load_subagent_meta(*key)
    lines, line = store.run_lines, line_of(meta)
    if end is None and not since or not line:
        return meta, None, 0
    if end is not None and end[0]:
        there = lines.stored(line, end[0] - 1, 1)
        same = there and [there[0][0], digest(to_text(there[0][1]))] == end
        since = end[0] if same else 0
    rows, size = [], 0
    while size < _TEXT_BYTES and (some := lines.stored(line, since, _ROWS_AT_ONCE)):
        for number, row in some:
            rows.append([number, lines.at_home(row, None) if whole else row])
            size += len(to_text(rows[-1][1]))
        since = some[-1][0]
    if not rows:
        return meta, None, 0
    more = since if lines.last(line) > since else 0
    return meta, to_text({"line": line, "rows": rows}).encode("ascii"), more


__all__ = ["RunTee"]
