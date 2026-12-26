"""``place.*``: the files of the place a creature works at, for the page."""

from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.errors import KTError, WorkspaceFileError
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


async def ask_page(hands: Any, do: str, **given: Any) -> Any:
    """One of the functions of ``there/page.py``; a line that is not there is told as an
    error of files."""
    try:
        return await hands.ask(f"{PAGE}:{do}", **given)
    except WorkspaceFileError:
        raise
    except KTError as error:
        raise WorkspaceFileError("away", str(error)) from None


def _hands(service: LocalTerrariumService, creature_id: str) -> Any:
    hands = service.engine.get_creature(creature_id).agent.hands
    if hands is None:
        raise WorkspaceFileError("missing", "This creature works on its own computer.")
    return hands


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
    service: LocalTerrariumService, *, creature_id: str, do: str, given: dict[str, Any]
) -> Any:
    """List, read or change files of the place ``creature_id`` works at."""
    if do not in WAYS:
        raise ValueError(f"no such way to ask for files: {do}")
    return await ask_page(_hands(service, creature_id), do, **given)


@node_stream("place.upload")
async def place_upload(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    creature_id: str,
    path: str,
    replace: bool,
) -> None:
    """Save the bytes of the ``data`` frames as ``path`` there once ``end`` arrives."""
    hands = _hands(service, creature_id)
    await port.send(await save(hands, path, _sent(port), replace=replace))


__all__ = ["PAGE", "WAYS", "ask_page", "place_files", "place_upload", "save"]
