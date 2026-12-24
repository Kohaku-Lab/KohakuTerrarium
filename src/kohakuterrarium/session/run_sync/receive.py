"""The controller's end: keep the sub-agent runs that workers send for their sessions."""

import asyncio
import base64
import os
import re
from collections.abc import Callable, Mapping
from contextlib import suppress
from hashlib import sha256
from pathlib import Path
from typing import Any

from kohakuterrarium.session.run_sync.marks import (
    HELD,
    fingerprint,
    standing,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.artifacts import (
    INCOMING_RUNS,
    artifacts_folder,
)
from kohakuterrarium.session.store.records.subagents import RunKey
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SHA256 = re.compile(r"[0-9a-f]{64}")


class RunReceiver:
    """Writes runs into the store ``store_for`` names for a session.

    A conversation is gathered in a file beside the copy, where a broken transfer goes
    on later, and gets into the store once it is complete.
    """

    TYPES = frozenset({"runs", "run_piece"})

    def __init__(self, store_for: Callable[[str], SessionStore]) -> None:
        self._store_for = store_for

    async def handle(
        self, type_: str, session_id: str, body: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Answer one message of the worker whose session it is."""
        store = self._store_for(session_id)
        if type_ == "runs":
            return {"runs": await store.run(_compare, store, body)}
        key = _key(body["run"])
        if "sha256" not in body:
            await store.run(store.keep_subagent, key, dict(body["meta"]))
            return {"kept": True}
        partial = _partial(store, key, body)
        data = base64.b64decode(body["data"], validate=True)
        # Through the store, which takes nothing once its session is being deleted.
        held = await store.run(_gather, partial, body["offset"], data)
        if held < body["size"]:
            return {"held": held}
        if "meta" not in body:
            # The end alone says what is known of the run.
            return {"held": max(0, held - 1)}
        whole = await asyncio.to_thread(_is_whole, partial, body)
        try:
            if whole:
                await store.run(store.keep_subagent, key, dict(body["meta"]), partial)
        finally:
            await asyncio.to_thread(_forget, partial)
        return {"kept": whole}


def _key(named: Any) -> RunKey:
    parent, name, run = named
    if not (isinstance(parent, str) and isinstance(name, str) and type(run) is int):
        raise ValueError(f"not a run: {named!r}")
    return RunKey(parent, name, run)


def _compare(store: SessionStore, body: Mapping[str, Any]) -> list[str]:
    """What the copy has of each run it is asked about."""
    asked = [(_key(key), sent) for *key, sent in _split(body["runs"])]
    held = store.subagent_metas([key for key, _ in asked])
    found = []
    for key, sent in asked:
        there = held.get(key)
        kept = there is not None and body.get("only_new")
        found.append(HELD if kept else standing(there, sent))
    return found


def _split(rows: list[list[Any]]) -> list[list[Any]]:
    return [[*row[:3], row[3:]] for row in rows]


def _partial(store: SessionStore, key: RunKey, body: Mapping[str, Any]) -> Path:
    """Where a conversation is gathered; its name says of which run and content."""
    if not _SHA256.fullmatch(body["sha256"]):
        raise ValueError("not a fingerprint")
    folder = artifacts_folder(Path(store.path)) / INCOMING_RUNS
    return folder / f"{sha256(key.prefix.encode()).hexdigest()[:16]}.{body['sha256']}"


def _gather(partial: Path, offset: int, data: bytes) -> int:
    """Add a piece that follows what is there; return how many bytes are there now."""
    if offset == 0:
        partial.parent.mkdir(parents=True, exist_ok=True)
        run = partial.name.partition(".")[0]
        for other in partial.parent.glob(f"{run}.*"):
            if other != partial:
                other.unlink(missing_ok=True)
        partial.touch()
    with partial.open("ab") as file:
        held = file.tell()
        if offset == held:
            file.write(data)
            held += len(data)
    return held


def _is_whole(partial: Path, body: Mapping[str, Any]) -> bool:
    """Whether the file is the conversation that was announced, as JSON text.

    Anything else could be taken for a packed value when it is read again.
    """
    with partial.open("rb") as file:
        starts = file.read(1)
    whole = starts in (b"{", b"[") and fingerprint(partial) == body["sha256"]
    if not whole:
        logger.warning("sub-agent run refused", run=str(body["run"]))
    return whole


def _forget(partial: Path) -> None:
    partial.unlink(missing_ok=True)
    for folder in (partial.parent, partial.parent.parent):
        with suppress(OSError):  # Others are in it.
            os.rmdir(folder)


__all__ = ["RunReceiver"]
