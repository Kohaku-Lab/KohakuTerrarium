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

from kohakuterrarium.llm.media.stored import (
    INCOMING_RUNS,
    artifacts_folder,
)
from kohakuterrarium.session.run_sync.bring import RunsHeld, make_room
from kohakuterrarium.session.run_sync.marks import (
    HELD,
    MISSING,
    end_of,
    fingerprint,
    mark,
)
from kohakuterrarium.session.state_sync.values import from_text
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.alone import write_alone
from kohakuterrarium.session.store.records.run_facts import RunKey
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SHA256 = re.compile(r"[0-9a-f]{64}")


class RunReceiver:
    """Writes runs into the store ``store_for`` names for a session.

    What was said comes as rows, some at a time. They are gathered in a file beside the
    copy, where a broken transfer goes on later, and get into the store once they are
    complete.
    """

    TYPES = frozenset({"runs", "run_piece"})

    def __init__(self, store_for: Callable[[str], SessionStore]) -> None:
        self._store_for = store_for

    async def handle(
        self, type_: str, session_id: str, body: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Answer one message of the worker whose session it is.

        A run gets the number it has there. One of another machine that has it here
        moves to a free number.
        """
        store = self._store_for(session_id)
        if type_ == "runs":
            return await store.run(_compare, store, body)
        key = _key(body["run"])
        if "sha256" not in body:
            await store.run(write_alone, store, _keep, store, key, body["meta"], None)
            return {"kept": True}
        partial = _partial(store, key, body)
        data = base64.b64decode(body["data"], validate=True)
        # Through the store, which takes nothing once its session is being deleted.
        held = await store.run(_gather, partial, body["offset"], data)
        if held < body["size"]:
            return {"held": held}
        if "meta" not in body and not body.get("more"):
            # The end alone says what is known of the run.
            return {"held": max(0, held - 1)}
        whole = await asyncio.to_thread(_is_whole, partial, body)
        try:
            if whole:
                await store.run(
                    write_alone, store, _keep, store, key, body.get("meta"), partial
                )
        finally:
            await asyncio.to_thread(_forget, partial)
        return {"kept": whole}


def runs_missing(path: Path, body: Mapping[str, Any]) -> list[str]:
    """Which of the runs asked about the session at ``path`` lacks (blocking).

    Another machine has it now, so the numbers say nothing, but the jobs do.
    """
    store = SessionStore.open_readonly(path)
    try:
        held = RunsHeld.of(store)
    finally:
        store.close(update_status=False)
    return [
        HELD if held.has(_key(key), job, ts) else MISSING
        for *key, ts, _digest, job in body["runs"]
    ]


def _keep(
    store: SessionStore, key: RunKey, meta: dict[str, Any] | None, said: Path | None
) -> None:
    """Write rows that were ``said``, and with the last of them what is known."""
    with store.as_one():
        if said is not None:
            store.run_lines.store(*_told(from_text(said.read_text("ascii"))))
        if meta is not None:
            make_room(store, key, meta)
            store.keep_subagent(key, dict(meta))


def _told(sent: Any) -> tuple[str, list[tuple[int, dict]]]:
    """The conversation that some rows belong to, and the rows by their numbers."""
    line, rows = sent["line"], sent["rows"]
    if not (line and isinstance(line, str)) or not all(
        type(number) is int and number > 0 and isinstance(row, dict)
        for number, row in rows
    ):
        raise ValueError("not rows of a conversation")
    return line, rows


def _key(named: Any) -> RunKey:
    parent, name, run = named
    if not (isinstance(parent, str) and isinstance(name, str) and type(run) is int):
        raise ValueError(f"not a run: {named!r}")
    return RunKey(parent, name, run)


def _compare(store: SessionStore, body: Mapping[str, Any]) -> dict[str, Any]:
    """Whether the copy has each run it is asked about, and which rows of it."""
    asked = [
        (_key(key), sent, str(job or "")) for *key, sent, job in _split(body["runs"])
    ]
    held = store.subagent_metas([key for key, _, _ in asked])
    found = []
    for key, sent, _ in asked:
        there = held.get(key)
        kept = there is not None and (body.get("only_new") or mark(there) == sent)
        found.append(HELD if kept else MISSING)
    return {"runs": found, "ends": [end_of(store, line) for _, _, line in asked]}


def _split(rows: list[list[Any]]) -> list[list[Any]]:
    return [[*row[:3], row[3:5], row[5]] for row in rows]


def _partial(store: SessionStore, key: RunKey, body: Mapping[str, Any]) -> Path:
    """Where rows are gathered; its name says of which run and content."""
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
    """Whether the file is what was announced."""
    whole = fingerprint(partial) == body["sha256"]
    if not whole:
        logger.warning("sub-agent run refused", run=str(body["run"]))
    return whole


def _forget(partial: Path) -> None:
    partial.unlink(missing_ok=True)
    for folder in (partial.parent, partial.parent.parent):
        with suppress(OSError):  # Others are in it.
            os.rmdir(folder)


__all__ = ["RunReceiver", "runs_missing"]
