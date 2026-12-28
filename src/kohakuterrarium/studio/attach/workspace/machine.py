"""The files of another machine, asked through the node that runs there."""

from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.laboratory.delivery.pace import Pace, pace_to
from kohakuterrarium.studio.attach.workspace.pieces import send_in_pieces
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_in_parts
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService


def pace_from(service: "TerrariumService", whom: str) -> Pace:
    """The pace of files asked from ``whom``: a machine or one of its creatures."""
    return pace_to(service, f"from {whom}")


@contextmanager
def readable_refusals(where: str) -> Iterator[None]:
    """Say what to do when the machine is too old to answer."""
    try:
        yield
    except NodeOperationError as exc:
        raise WorkspaceFileError("remote", str(exc)) from None


async def send_upload(
    service: "TerrariumService",
    name: str,
    args: dict[str, Any],
    chunks: AsyncIterator[bytes],
    *,
    node: str | None = None,
    creature: str | None = None,
) -> dict[str, Any]:
    """Send the bytes to the stream ``name`` as they arrive; returns its last answer."""
    where = node or "that machine"
    with readable_refusals(where):
        stream = await service.node_stream(name, args, node=node, creature=creature)
    async with stream:
        pace = pace_to(service, f"to {node or creature}")
        return await send_in_pieces(stream, chunks, pace, where)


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

    async def browse(self, path: str | None) -> dict[str, Any]:
        return await self._call("browse", path=path)

    async def find(self, root: str, query: str) -> dict[str, Any]:
        return await self._call("find", root=root, query=query)

    async def read(self, path: str) -> dict[str, Any]:
        return await self._call("read", path=path)

    async def open(self, path: str, within: str | None = None) -> FileSource:
        held = {} if within is None else {"within": within}
        return await file_in_parts(
            lambda offset, size: self._call(
                "part", path=path, offset=offset, size=size, **held
            ),
            pace_from(self._service, self._node),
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


class PlaceFiles(NodeFiles):
    """The files of ``place``, where creatures of ``node`` work, asked through it."""

    def __init__(self, service: "TerrariumService", node: str, place: str) -> None:
        super().__init__(service, node, private_closed=False)
        self._place = place

    async def _call(self, name: str, **args: Any) -> Any:
        args.pop("private_closed", None)
        asked = {"place": self._place, "do": name, "given": args}
        with readable_refusals(self._node):
            return await self._service.node_call("place.files", asked, node=self._node)

    async def upload(
        self, path: str, chunks: AsyncIterator[bytes], *, replace: bool
    ) -> dict[str, Any]:
        args = {"place": self._place, "path": path, "replace": replace}
        return await send_upload(
            self._service, "place.upload", args, chunks, node=self._node
        )


__all__ = ["NodeFiles", "PlaceFiles", "pace_from", "readable_refusals", "send_upload"]
