"""The worker's end: send the sub-agent runs that the controller's copy lacks."""

import asyncio
import base64
import hashlib
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from kohakuterrarium.laboratory._internal.client import RequestFailedError
from kohakuterrarium.laboratory.delivery.pace import last_to
from kohakuterrarium.session.following import (
    FIRST_RETRY_SECONDS,
    Follower,
    NotTakenError,
)
from kohakuterrarium.session.json_safe import json_safe
from kohakuterrarium.session.run_sync.marks import HELD, MISSING, mark
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.subagents import RunKey
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_RUNS_PER_QUESTION = 200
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
        self._at_close: dict[RunKey, dict[str, Any]] | None = None
        self._last = last_to(node, target)
        super().__init__(session_id, node, namespace, target, what="sub-agent runs")

    def closing(self, store: SessionStore) -> None:
        """Note the runs of a store that closes.

        Its file is only opened again for a conversation that the controller lacks.
        """
        self._at_close = _ended(store, named=None, all_=True)

    async def _bring(self, named: set[RunKey] | None) -> bool:
        await self._free()
        if (metas := self._at_close) is None:
            metas = await self._from_store(
                partial(_ended, named=named, all_=self._ending), nothing={}
            )
        keys = sorted(metas, key=lambda key: metas[key].get("ts") or 0, reverse=True)
        done = True
        for start in range(0, len(keys), _RUNS_PER_QUESTION):
            some = keys[start : start + _RUNS_PER_QUESTION]
            marks = [
                [*key, *mark(metas[key]), metas[key].get("job_id")] for key in some
            ]
            how = {"only_new": self._only_new, **self._of}
            answer = await self._ask("runs", runs=marks, **how)
            if answer["runs"] is None:
                raise NotTakenError(self._session_id)
            for key, standing in zip(some, answer["runs"]):
                if standing != HELD:
                    done &= await self._send_or_leave(key, standing == MISSING)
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

    async def _send_or_leave(self, key: RunKey, whole: bool) -> bool:
        """Whether the controller has the run, with its conversation if ``whole``."""
        for left in reversed(range(_TRIES)):
            try:
                if await self._send_run(key, whole):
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

    async def _send_run(self, key: RunKey, whole: bool) -> bool:
        """Send one run from where the controller has it; whether it was kept."""
        meta, text = await self._from_store(
            partial(_run, key=key, whole=whole), nothing=(None, None)
        )
        if meta is None:
            return True
        meta = json_safe(meta)
        about = {"run": list(key), **self._of}
        if text is None:
            return (await self._ask("run_piece", **about, meta=meta))["kept"]
        digest = await asyncio.to_thread(hashlib.sha256, text)
        about |= {"size": len(text), "sha256": digest.hexdigest()}

        async def send(room: int) -> tuple[int, dict[str, Any]]:
            data = text[at : at + room]
            body = {**about, "offset": at, "data": base64.b64encode(data).decode()}
            # The metadata comes with the end, so that no reader sees half a run.
            if at + len(data) == len(text):
                body["meta"] = meta
            return len(data), await self._ask("run_piece", **body)

        at = 0
        while True:
            await self._free()
            link = getattr(self._node, "link", None)
            answer = await self._last.send(link, send)
            if "kept" in answer:
                return answer["kept"]
            at = answer["held"]


def _ended(
    store: SessionStore, *, named: set[RunKey] | None, all_: bool
) -> dict[RunKey, dict[str, Any]]:
    """The metadata of the ``named`` runs, or of every one, without those that go on.

    With ``all_`` the session has ended, and so has each of its runs.
    """
    metas = store.subagent_metas(store.subagent_keys() if named is None else named)
    return {
        key: meta
        for key, meta in metas.items()
        if isinstance(meta, dict) and (all_ or meta.get("status") != "running")
    }


def _run(
    store: SessionStore, *, key: RunKey, whole: bool
) -> tuple[dict[str, Any] | None, bytes | None]:
    """The metadata of a run and, if ``whole``, its conversation."""
    meta = store.load_subagent_meta(*key)
    text = store.load_subagent_conversation(*key) if whole else None
    return meta, None if text is None else text.encode()


__all__ = ["RunTee"]
