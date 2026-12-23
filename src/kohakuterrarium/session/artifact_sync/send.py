"""The worker's end: send what the controller's copy of an artifact folder lacks."""

import asyncio
import base64
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import suppress
from pathlib import Path
from typing import Any, TypeVar
from uuid import uuid4

from kohakuterrarium.laboratory._internal.client import (
    RequestFailedError,
    RequestRefusedError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory.delivery.pace import pace_to
from kohakuterrarium.laboratory.protocols import LabLink
from kohakuterrarium.session.artifact_sync.names import FileState, folder_files, state
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_T = TypeVar("_T")

# How long the controller has to answer one message.
_ANSWER_SECONDS = 60.0
_FIRST_RETRY_SECONDS = 0.5
_LAST_RETRY_SECONDS = 30.0
_NAMES_PER_QUESTION = 500
# After this many tries in a row a file is left for the next look at the folder.
_TRIES = 3


class _NotTaken(Exception):
    """The controller takes no artifacts of this session, now or at all."""


class _NotReadable(Exception):
    """The file cannot be read on this machine."""


async def _on_disk(read: Callable[..., _T], *args: Any) -> _T:
    try:
        return await asyncio.to_thread(read, *args)
    except OSError as exc:
        raise _NotReadable(str(exc)) from exc


class ArtifactTee:
    """Sends the files of ``folder`` to the controller's copy of ``session_id``.

    A file goes when :meth:`note` names it; the whole folder is compared at the
    start, after a lost connection and at the end.
    """

    def __init__(
        self, session_id: str, folder: Path, node: Any, namespace: str, target: str
    ) -> None:
        self._session_id = session_id
        self._folder = folder
        self._node = node
        self._namespace = namespace
        self._target = target
        self._pace = pace_to(node, target)
        self._loop = asyncio.get_running_loop()
        self._named: set[str] = set()
        self._compare = True
        self._ending = False
        self._whole = False
        self._wake = asyncio.Event()
        self._wake.set()
        self._task = self._loop.create_task(self._run())

    def note(self, name: str) -> None:
        """Have ``name`` sent; callable from any thread."""
        with suppress(RuntimeError):  # The loop closed during shutdown.
            self._loop.call_soon_threadsafe(self._add, name)

    def _add(self, name: str) -> None:
        self._named.add(name)
        self._wake.set()

    async def finish(self) -> bool:
        """Send what is left; whether the controller has every file it can get."""
        self._ending = self._compare = True
        self._wake.set()
        await self._task
        return self._whole

    def stop(self) -> None:
        """Send nothing more."""
        self._task.cancel()

    async def _run(self) -> None:
        pause = _FIRST_RETRY_SECONDS
        while True:
            await self._wake.wait()
            self._wake.clear()
            compare, self._compare = self._compare, False
            named, self._named = self._named, set()
            try:
                await self._bring(None if compare else named)
            except (RequestRefusedError, ServiceNotAvailableError):
                self._whole = True  # An older controller keeps no artifacts.
                return
            except Exception as exc:
                if self._ending and isinstance(exc, _NotTaken):
                    self._whole = False
                    return
                logger.debug(
                    "artifacts wait to be sent",
                    session_id=self._session_id,
                    error=str(exc),
                )
                self._compare = True
                self._wake.set()
                await asyncio.sleep(pause)
                pause = min(pause * 2, _LAST_RETRY_SECONDS)
                if isinstance(self._node, LabLink):
                    await self._node.linked()
                continue
            pause = _FIRST_RETRY_SECONDS
            if self._ending and not self._wake.is_set():
                return

    async def _bring(self, named: Iterable[str] | None) -> None:
        """Send the ``named`` files, or all, that the controller does not have."""
        files = await asyncio.to_thread(folder_files, self._folder, named)
        left = False
        for some in _in_groups(files):
            answer = await self._ask("artifacts", files=some)
            if answer["missing"] is None:
                raise _NotTaken(self._session_id)
            for name in answer["missing"]:
                left |= not await self._send_or_leave(name)
        if named is None or left:
            self._whole = not left

    async def _send_or_leave(self, name: str) -> bool:
        """Whether the controller has the file, or can never get it."""
        for left in reversed(range(_TRIES)):
            try:
                if await self._send_file(name):
                    return True
            except RequestFailedError as exc:
                logger.debug("artifact not taken", artifact=name, error=str(exc))
            except _NotReadable as exc:
                logger.warning(
                    "artifact not readable",
                    session_id=self._session_id,
                    artifact=name,
                    error=str(exc),
                )
                return True
            if left:
                await asyncio.sleep(_FIRST_RETRY_SECONDS)
        logger.warning(
            "artifact not in the controller's copy",
            session_id=self._session_id,
            artifact=name,
        )
        return False

    async def _send_file(self, name: str) -> bool:
        """Send one file in pieces; False when it changed or was not kept."""
        path = self._folder / name
        found = await _on_disk(state, path)
        transfer = {"name": name, "transfer": uuid4().hex, "state": list(found)}
        pieces: set[asyncio.Task] = set()
        try:
            with await _on_disk(path.open, "rb") as handle:
                offset = 0
                while offset < found.size:
                    room = await self._pace.take()
                    try:
                        data = await _on_disk(handle.read, room)
                        pieces.add(self._send_piece(transfer, offset, data, room))
                    except BaseException:
                        self._pace.give_back(room)
                        raise
                    if not data:
                        break
                    offset += len(data)
                    for piece in [one for one in pieces if one.done()]:
                        pieces.discard(piece)
                        piece.result()
            await asyncio.gather(*pieces)
        finally:
            for piece in pieces:
                piece.cancel()
        whole = found == await _on_disk(state, path)
        answer = await self._ask("artifact_end", **transfer, whole=whole)
        return answer["kept"]

    def _send_piece(
        self, transfer: dict[str, Any], offset: int, data: bytes, room: int
    ) -> asyncio.Task:
        text = base64.b64encode(data).decode("ascii")
        taken_at = time.monotonic()
        piece = asyncio.create_task(
            self._ask("artifact_piece", **transfer, offset=offset, data=text)
        )
        piece.add_done_callback(lambda _: self._pace.done(room, taken_at))
        return piece

    async def _ask(self, type_: str, **body: Any) -> dict[str, Any]:
        answer = await self._node.request(
            to_node=self._target,
            namespace=self._namespace,
            type=type_,
            body={"session_id": self._session_id, **body},
            timeout=_ANSWER_SECONDS,
        )
        error = answer.get("error")
        if error is None:
            return answer
        if error.get("kind") == "unknown_type":
            raise ServiceNotAvailableError("the controller keeps no artifacts")
        raise RuntimeError(error.get("message") or "refused")


def _in_groups(files: dict[str, FileState]) -> Iterator[dict[str, list[int]]]:
    names = list(files)
    for start in range(0, len(names), _NAMES_PER_QUESTION):
        group = names[start : start + _NAMES_PER_QUESTION]
        yield {name: list(files[name]) for name in group}


__all__ = ["ArtifactTee"]
