"""The files of another machine, asked through the node that runs there."""

import base64
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.workspace.source import (
    PART_BYTES,
    FileSource,
    file_in_parts,
)
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

# Bytes of an upload that may be on the way at once.
_AHEAD_BYTES = 4 * PART_BYTES


@contextmanager
def readable_refusals(where: str) -> Iterator[None]:
    """Say what to do when the machine is too old to answer."""
    try:
        yield
    except NodeOperationError:
        raise WorkspaceFileError(
            "remote", f"Update KohakuTerrarium on {where} to use its files from here"
        ) from None


async def _in_pieces(chunks: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    """The same bytes in pieces that each fit a message."""
    waiting = bytearray()
    async for chunk in chunks:
        waiting += chunk
        while len(waiting) >= PART_BYTES:
            yield bytes(waiting[:PART_BYTES])
            del waiting[:PART_BYTES]
    if waiting:
        yield bytes(waiting)


async def send_upload(
    service: "TerrariumService",
    name: str,
    args: dict[str, Any],
    chunks: AsyncIterator[bytes],
    *,
    node: str | None = None,
    creature: str | None = None,
) -> dict[str, Any]:
    """Send the bytes to the stream ``name`` as they arrive; returns its last answer.

    They are never far ahead of the disk there.
    """
    where = node or "that machine"
    unfinished = WorkspaceFileError("failed", f"{where} did not finish the upload")
    with readable_refusals(where):
        stream = await service.node_stream(name, args, node=node, creature=creature)
    async with stream:
        ahead = 0
        async for piece in _in_pieces(chunks):
            await stream.send({"data": base64.b64encode(piece).decode("ascii")})
            ahead += len(piece)
            while ahead >= _AHEAD_BYTES:
                frame = await anext(stream, None)
                if frame is None:
                    raise unfinished
                ahead -= frame["taken"]
        await stream.send({"end": True})
        async for frame in stream:
            if "size" in frame:
                return frame
    raise unfinished


class NodeFiles:
    """The file operations of ``node``; ``private_closed`` as in ``files.*``."""

    def __init__(
        self, service: "TerrariumService", node: str, *, private_closed: bool
    ) -> None:
        self._service = service
        self._node = node
        self._private_closed = private_closed

    async def _call(self, name: str, **args: Any) -> Any:
        args["private_closed"] = self._private_closed
        with readable_refusals(self._node):
            return await self._service.node_call(f"files.{name}", args, node=self._node)

    async def tree(self, root: str, depth: int) -> dict[str, Any]:
        return await self._call("tree", root=root, depth=depth)

    async def read(self, path: str) -> dict[str, Any]:
        return await self._call("read", path=path)

    async def open(self, path: str) -> FileSource:
        return await file_in_parts(
            lambda offset: self._call("part", path=path, offset=offset)
        )

    async def write(self, path: str, content: str) -> dict[str, Any]:
        return await self._call("write", path=path, content=content)

    async def rename(self, old_path: str, new_path: str) -> dict[str, Any]:
        return await self._call("rename", old_path=old_path, new_path=new_path)

    async def delete(self, path: str) -> dict[str, Any]:
        return await self._call("delete", path=path)

    async def mkdir(self, path: str) -> dict[str, Any]:
        return await self._call("mkdir", path=path)

    async def space(self, path: str) -> dict[str, Any]:
        return await self._call("space", path=path)

    async def upload(
        self, path: str, chunks: AsyncIterator[bytes], *, replace: bool
    ) -> dict[str, Any]:
        args = {
            "path": path,
            "replace": replace,
            "private_closed": self._private_closed,
        }
        return await send_upload(
            self._service, "files.upload", args, chunks, node=self._node
        )


__all__ = ["NodeFiles", "readable_refusals", "send_upload"]
