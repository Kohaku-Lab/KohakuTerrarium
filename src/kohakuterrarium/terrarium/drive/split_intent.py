"""Durable journal for completing session-backed graph splits after interruption."""

import asyncio
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from uuid import uuid4

from kohakuterrarium.terrarium.drive.store.store import SqliteDriveRepository
from kohakuterrarium.utils.file.atomic import replace_file
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.file.names import names_in
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SUFFIX = ".split-intent.json"


def write_split_intent(
    source_sidecar: str,
    repositories: dict[str, str],
    sessions: dict[str, str],
    payloads: dict[str, dict],
) -> Path:
    """Persist a replayable split before publishing any child repository.

    The temporary file is flushed and atomically replaced so recovery never sees
    a partially written intent.
    """
    path = Path(source_sidecar + _SUFFIX)
    data = {
        "version": 1,
        "operation_id": uuid4().hex,
        "source_sidecar": source_sidecar,
        "repositories": repositories,
        "sessions": sessions,
        "payloads": payloads,
    }
    tmp = path.with_name(f"{path.name}.tmp-{uuid4().hex}")
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    try:
        with open(tmp, "xb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        replace_file(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def complete_split_intent(path: str | Path) -> None:
    Path(path).unlink(missing_ok=True)


def _under_way(intent: Path) -> FileLock:
    """The lock that is held while the split of ``intent`` is carried out."""
    return FileLock(intent.with_name(intent.name + ".lock"))


@contextmanager
def journaled_split(
    source_sidecar: str,
    repositories: dict[str, str],
    sessions: dict[str, str],
    payloads: dict[str, dict],
) -> Iterator[None]:
    """Keep the intent of the split that the block carries out.

    It stays when the block fails. Meanwhile no other engine on this folder takes it
    for the rest of a crash.
    """
    lock = _under_way(Path(source_sidecar + _SUFFIX))
    lock.acquire()
    try:
        intent = write_split_intent(source_sidecar, repositories, sessions, payloads)
        yield
        complete_split_intent(intent)
    finally:
        lock.release()
        with suppress(OSError):
            lock.path.unlink(missing_ok=True)


async def recover_split_intents(directory: str | Path) -> int:
    """Roll unfinished split intents forward into every surviving child.

    Intents whose session files no longer exist are discarded because their
    child repositories are no longer publishable. A split that is still being
    carried out is left alone.
    """
    root = Path(directory)
    recovered = 0
    for name in await asyncio.to_thread(names_in, root):
        if not name.endswith(_SUFFIX):
            continue
        path = root / name
        lock = _under_way(path)
        try:
            lock.acquire()
        except FileLockBusy:
            continue
        try:
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            sessions = data["sessions"]
            if any(
                not Path(session_path).is_file() for session_path in sessions.values()
            ):
                complete_split_intent(path)
                continue
            repositories = data["repositories"]
            payloads = data["payloads"]
            for graph_id, repository_path in repositories.items():
                repo = SqliteDriveRepository(repository_path)
                try:
                    await repo.replace_rows(payloads[graph_id])
                finally:
                    repo.close_blocking()
            complete_split_intent(path)
            recovered += 1
        except Exception:
            logger.exception("Drive split intent recovery failed", intent=str(path))
            raise
        finally:
            lock.release()
            with suppress(OSError):
                lock.path.unlink(missing_ok=True)
    return recovered


__all__ = [
    "complete_split_intent",
    "journaled_split",
    "recover_split_intents",
    "write_split_intent",
]
