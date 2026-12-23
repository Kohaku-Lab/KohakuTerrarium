"""Files of one creature: its working directory and its session's artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. The node
of the creature resolves them and refuses all that lies outside those two places.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.attach.session_creature import find_session_creature

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

# Raises when the caller may not use a resolved path of the working directory.
PathCheck = Callable[[Path], None]

PART_BYTES = 256 * 1024
# Parts of a file that may be on their way to the machine of the creature.
PARTS_AHEAD = 16


async def _addressed(
    service: "TerrariumService", session_id: str, name: str
) -> tuple["TerrariumService", str]:
    """The service to ask and the id of the creature called ``name``."""
    service = local_service(service) or service
    creature = await find_session_creature(service, session_id, name)
    if creature is None:
        raise WorkspaceFileError(
            "not_running", "Start this session to read files from its folder."
        )
    return service, creature.creature_id


async def _read(
    service: "TerrariumService",
    session_id: str,
    name: str,
    path: str,
    *,
    check: PathCheck | None,
    raw: bool,
) -> dict[str, Any]:
    service, creature_id = await _addressed(service, session_id, name)
    asked = {"creature_id": creature_id, "path": path}
    where = {"creature": creature_id}
    approved = await service.node_call("creatures.locate_file", asked, **where)
    if approved is not None and check is not None:
        await asyncio.to_thread(check, Path(approved))
    return await service.node_call(
        "creatures.read_file", {**asked, "approved": approved, "raw": raw}, **where
    )


async def read_file(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    path: str,
    *,
    check: PathCheck | None = None,
) -> dict[str, Any]:
    """Read a text file for a creature, with the metadata of the unscoped read."""
    return await _read(service, session_id, creature_id, path, check=check, raw=False)


async def read_file_raw(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    path: str,
    *,
    check: PathCheck | None = None,
) -> tuple[bytes, str]:
    """Read a file's bytes and media type for a creature; HTML comes back as text."""
    found = await _read(service, session_id, creature_id, path, check=check, raw=True)
    return found["data"], found["media_type"]


async def _parts(chunks: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    async for chunk in chunks:
        for start in range(0, len(chunk), PART_BYTES):
            yield chunk[start : start + PART_BYTES]


async def save_attachment(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    name: str,
    chunks: AsyncIterator[bytes],
    *,
    check: PathCheck | None = None,
) -> dict[str, Any]:
    """Save a file attached to a message in the creature's working directory."""
    service, creature_id = await _addressed(service, session_id, creature_id)
    where = {"creature": creature_id}
    path = await service.node_call(
        "creatures.new_attachment", {"creature_id": creature_id, "name": name}, **where
    )
    if check is not None:
        await asyncio.to_thread(check, Path(path))
    stream = await service.node_stream(
        "creatures.write_attachment",
        {"creature_id": creature_id, "path": path},
        **where,
    )
    async with stream:
        ahead = 0
        async for part in _parts(chunks):
            await stream.send({"data": part})
            ahead += 1
            if ahead >= PARTS_AHEAD:
                await anext(stream)
                ahead -= 1
        await stream.send({"end": True})
        async for frame in stream:
            if "saved" in frame:
                return frame["saved"]
    raise WorkspaceFileError("denied", f"{name} was not saved.")
