"""The worker's end: send what creatures keep and the controller's copy lacks."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from functools import partial
from typing import Any

from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.laboratory.delivery.pace import last_to
from kohakuterrarium.session.following import Follower, NotTakenError
from kohakuterrarium.session.state_sync.shelves import Kept, Shelf
from kohakuterrarium.session.state_sync.values import digest, to_text
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What is written within this time of the last sending is sent together.
_JOIN_SECONDS = 1.0

Read = Callable[[Callable[[SessionStore], Any]], Awaitable[Any]]
# Noted in place of a row when any may have changed.
EVERY = None


class StateTee(Follower):
    """Sends each row of a ``shelf`` that belongs to a copy of the session.

    ``read`` calls a function with the session's store. ``free`` is waited for before
    each piece, so that the records go first. Only the last value of a row is sent,
    and none that the copy has. A deleted row goes from the copy too.
    """

    def __init__(
        self,
        shelf: Shelf,
        session_id: str,
        read: Read,
        node: Any,
        namespace: str,
        target: str,
        *,
        free: Callable[[], Awaitable[None]],
    ) -> None:
        self._shelf = shelf
        self._read = read
        self._free = free
        self._at_close: Kept | None = None
        # The digest of each row as the copy has it.
        self._held: dict[str, str] = {}
        # The rows that were said to stay here.
        self._told: set[str] = set()
        self._sent_at = -_JOIN_SECONDS
        self._ends = asyncio.Event()
        self._last = last_to(node, target)
        super().__init__(session_id, node, namespace, target, what=shelf.what)

    def closing(self, store: SessionStore) -> None:
        """Note the rows of a store that closes, whose file is not opened again."""
        try:
            self._at_close = self._shelf.read(store, None)
        except Exception as exc:
            self._not_there(exc)

    async def finish(self) -> bool:
        self._ends.set()
        return await super().finish()

    async def _bring(self, named: set[str] | None) -> bool:
        if named is not None:
            await self._join()
            if EVERY in named:
                named = None
        await self._free()
        try:
            there, rows = self._at_close or await self._rows(named)
            while named and (more := self._referred(rows) - there.keys()):
                named = named | more
                there, rows = await self._rows(named)
            if named is not None and not all(there.values()):
                named = None
                there, rows = await self._rows(None)
        except Exception as exc:
            self._not_there(exc)
            return False
        texts = await asyncio.to_thread(self._texts, rows)
        try:
            if named is None:
                marks = {key: mark for key, (_, mark) in texts.items()}
                # Rows that cannot be sent stay in the copy as they are.
                unsent = sorted(there.keys() - marks.keys())
                answer = await self._ask(self._shelf.type, marks=marks, unsent=unsent)
                if answer["lacks"] is None:
                    raise NotTakenError(self._session_id)
                lacks = set(answer["lacks"])
                self._held = {k: mark for k, mark in marks.items() if k not in lacks}
            for key, (text, mark) in texts.items():
                if self._held.get(key) != mark:
                    await self._send_row(key, text, mark)
                    self._held[key] = mark
        except RequestFailedError as exc:
            self._not_there(exc)
            return False
        finally:
            self._sent_at = time.monotonic()
        return True

    async def _rows(self, named: set[str] | None) -> Kept:
        return await self._read(partial(self._shelf.read, named=named))

    def _referred(self, rows: dict[str, Any]) -> set[str]:
        """The rows without which these are of no use, and which the copy may lack."""
        found = {name for row in rows.values() for name in self._shelf.refers(row)}
        return found - self._held.keys()

    def _not_there(self, exc: Exception) -> None:
        logger.warning(
            "kept state not in the controller's copy",
            what=self._what,
            session_id=self._session_id,
            error=str(exc),
        )

    async def _join(self) -> None:
        """Wait for what else is written, unless the last sending was long ago."""
        left = self._sent_at + _JOIN_SECONDS - time.monotonic()
        if left > 0:
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._ends.wait(), left)

    def _texts(self, rows: dict[str, Any]) -> dict[str, tuple[str, str]]:
        """The text of each row and its digest, without those that cannot be sent."""
        found = {}
        for key, value in rows.items():
            try:
                text = to_text(value)
                if len(text) > (most := self._shelf.most):
                    raise ValueError(f"{len(text)} bytes are more than {most}")
            except (TypeError, ValueError, RecursionError) as exc:
                if key not in self._told:
                    self._told.add(key)
                    logger.warning(
                        "kept state stays on this machine",
                        session_id=self._session_id,
                        key=key,
                        error=str(exc),
                    )
                continue
            found[key] = (text, digest(text))
        return found

    async def _send_row(self, key: str, text: str, mark: str) -> None:
        about = {"key": key, "size": len(text), "sha256": mark}

        async def send(room: int) -> tuple[int, dict[str, Any]]:
            data = text[at : at + room]
            body = {**about, "offset": at, "data": data}
            return len(data), await self._ask(self._shelf.piece_type, **body)

        at = 0
        while True:
            await self._free()
            link = getattr(self._node, "link", None)
            answer = await self._last.send(link, send)
            if "kept" in answer:
                if not answer["kept"]:
                    raise NotTakenError(self._session_id)
                return
            at = answer["held"]


__all__ = ["EVERY", "StateTee"]
