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
        """Send the bytes on as they arrive, never far ahead of the disk there."""
        args = {
            "path": path,
            "replace": replace,
            "private_closed": self._private_closed,
        }
        with readable_refusals(self._node):
            stream = await self._service.node_stream(
                "files.upload", args, node=self._node
            )
        async with stream:
            ahead = 0
            async for piece in _in_pieces(chunks):
                await stream.send({"data": base64.b64encode(piece).decode("ascii")})
                ahead += len(piece)
                while ahead >= _AHEAD_BYTES:
                    frame = await anext(stream, None)
                    if frame is None:
                        raise self._unfinished()
                    ahead -= frame["taken"]
            await stream.send({"end": True})
            async for frame in stream:
                if "size" in frame:
                    return frame
        raise self._unfinished()

    def _unfinished(self) -> WorkspaceFileError:
        return WorkspaceFileError("failed", f"{self._node} did not finish the upload")


__all__ = ["NodeFiles", "readable_refusals"]
