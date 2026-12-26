"""``place.*``: the files of a place where creatures work, for the page."""

from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.hypha.pool import lead_to
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

PAGE = "kohakuterrarium.studio.node.at_place.there.page"
# What the page may ask of a place.
WAYS = frozenset(
    {"tree", "browse", "find", "read", "write", "rename", "delete", "mkdir", "space"}
    | {"part"}
)
PIECE = 256 * 1024


class AtText:
    """The line to a place that is named by its text, for as long as it is looked at."""

    def __init__(self, text: str) -> None:
        self._lead = lead_to(parse_place(text))

    async def ask(self, do: str, **given: Any) -> Any:
        """As :meth:`Hands.ask`; the line stays open a while after the last question."""
        user = object()
        self._lead.join(user)
        try:
            return await (await self._lead.get()).ask(do, **given)
        finally:
            self._lead.leave(user)


async def ask_page(hands: Any, do: str, **given: Any) -> Any:
    """One of the functions of ``there/page.py``; a line that is not there is told as an
    error of files."""
    try:
        return await hands.ask(f"{PAGE}:{do}", **given)
    except WorkspaceFileError:
        raise
    except KTError as error:
        raise WorkspaceFileError("away", str(error)) from None


async def save(
    hands: Any, path: str, chunks: AsyncIterator[bytes], *, replace: bool = False
) -> dict[str, Any]:
    """Save bytes as they arrive as a file there; it appears once it is whole."""
    waiting, at, begun = bytearray(), 0, False

    async def send(last: bool) -> None:
        nonlocal at, begun
        piece = bytes(waiting[:PIECE])
        del waiting[:PIECE]
        begun = True
        given = {"path": path, "at": at, "last": last, "replace": replace}
        await ask_page(hands, "take", data=piece, **given)
        at += len(piece)

    whole = False
    try:
        async for chunk in chunks:
            waiting += chunk
            while len(waiting) > PIECE:
                await send(False)
        await send(True)
        whole = True
    finally:
        if begun and not whole:
            await ask_page(hands, "drop", path=path)
    return {"success": True, "size": at}


async def _sent(port: NodePort) -> AsyncIterator[bytes]:
    port.ready()
    while "data" in (frame := await port.receive()):
        yield frame["data"]
        await port.send({"taken": len(frame["data"])})


@node_op("place.files")
async def place_files(
    service: LocalTerrariumService, *, place: str, do: str, given: dict[str, Any]
) -> Any:
    """List, read or change files of ``place``, as the machine of this node reaches it."""
    if do not in WAYS:
        raise ValueError(f"no such way to ask for files: {do}")
    return await ask_page(AtText(place), do, **given)


@node_stream("place.upload")
async def place_upload(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    place: str,
    path: str,
    replace: bool,
) -> None:
    """Save the bytes of the ``data`` frames as ``path`` there once ``end`` arrives."""
    await port.send(await save(AtText(place), path, _sent(port), replace=replace))


__all__ = ["PAGE", "WAYS", "AtText", "ask_page", "place_files", "place_upload", "save"]
