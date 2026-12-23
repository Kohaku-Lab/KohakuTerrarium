"""The controller's end: keep the artifacts that workers send for their sessions."""

import asyncio
import base64
import os
import shutil
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from kohakuterrarium.session.artifact_sync.names import (
    INCOMING_FOLDER,
    FileState,
    folder_files,
)
from kohakuterrarium.session.store.records.artifacts import (
    DELETED_SUFFIX,
    artifact_target,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class _Incoming:
    session_id: str
    partial: Path
    received: int = 0


class ArtifactReceiver:
    """Writes files into the artifact folder ``folder_of`` names for a session.

    A file gets its name once every piece arrived, so half a file is never seen.
    """

    TYPES = frozenset({"artifacts", "artifact_piece", "artifact_end"})

    def __init__(self, folder_of: Callable[[str], Path]) -> None:
        self._folder_of = folder_of
        # By the worker that sends and its name for the transfer.
        self._incoming: dict[tuple[str, str], _Incoming] = {}

    async def handle(
        self, type_: str, session_id: str, body: Mapping[str, Any], sender: str
    ) -> dict[str, Any]:
        """Answer one message of ``sender``, whose session it is."""
        folder = self._folder_of(session_id)
        if type_ == "artifacts":
            self._forget(session_id)
            missing = await asyncio.to_thread(_missing, folder, body["files"])
            return {"missing": missing}
        key = (sender, str(body["transfer"]))
        incoming = self._incoming.get(key)
        if incoming is None:
            partial = folder / INCOMING_FOLDER / uuid4().hex
            incoming = self._incoming[key] = _Incoming(session_id, partial)
        if type_ == "artifact_piece":
            data = base64.b64decode(body["data"], validate=True)
            await asyncio.to_thread(_write, incoming.partial, body["offset"], data)
            incoming.received += len(data)
            return {"taken": len(data)}
        del self._incoming[key]
        sent = FileState(*body["state"])
        if not body["whole"] or incoming.received != sent.size:
            await asyncio.to_thread(incoming.partial.unlink, missing_ok=True)
            return {"kept": False}
        kept = await asyncio.to_thread(_keep, folder, incoming, body["name"], sent)
        return {"kept": kept}

    def _forget(self, session_id: str) -> None:
        """Drop the transfers of ``session_id``: its worker starts them again."""
        for key in [
            key for key, one in self._incoming.items() if one.session_id == session_id
        ]:
            del self._incoming[key]


def _missing(folder: Path, files: Mapping[str, list[int]]) -> list[str]:
    """The names of ``files`` that ``folder`` does not hold in that state."""
    shutil.rmtree(folder / INCOMING_FOLDER, ignore_errors=True)
    allowed = []
    for name in files:
        try:
            artifact_target(folder, name)
        except ValueError:
            logger.warning("artifact name refused", artifact=name)
        else:
            allowed.append(name)
    here = folder_files(folder, allowed)
    return [name for name in allowed if here.get(name) != FileState(*files[name])]


def _write(path: Path, offset: int, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | _BINARY), "r+b") as handle:
        handle.seek(offset)
        handle.write(data)


def _keep(folder: Path, incoming: _Incoming, name: str, sent: FileState) -> bool:
    """Give a complete file its name; False when that is not possible now."""
    try:
        target = artifact_target(folder, name)
        if not sent.size:
            _write(incoming.partial, 0, b"")
        moment = sent.modified * 1_000_000
        os.utime(incoming.partial, ns=(moment, moment))
        target.parent.mkdir(parents=True, exist_ok=True)
        incoming.partial.replace(target)
        _follow_deletion(folder, name)
    except (OSError, ValueError) as exc:
        incoming.partial.unlink(missing_ok=True)
        logger.warning("artifact not kept", artifact=name, error=str(exc))
        return False
    return True


def _follow_deletion(folder: Path, name: str) -> None:
    """Delete the file whose mark arrived, or the mark of a file that is there again."""
    if name.endswith(DELETED_SUFFIX):
        artifact_target(folder, name.removesuffix(DELETED_SUFFIX)).unlink(
            missing_ok=True
        )
    else:
        artifact_target(folder, name + DELETED_SUFFIX).unlink(missing_ok=True)


_BINARY = getattr(os, "O_BINARY", 0)

__all__ = ["ArtifactReceiver"]
