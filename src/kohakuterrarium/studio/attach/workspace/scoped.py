"""Read files on behalf of one creature: its working directory and its session's artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. The node
of the creature resolves them and refuses all that lies outside those two places.
"""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio._runtime import local_service
from kohakuterrarium.studio.attach.session_creature import find_session_creature

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService

# Raises when the caller may not read a resolved path of the working directory.
PathCheck = Callable[[Path], None]


async def _read(
    service: "TerrariumService",
    session_id: str,
    name: str,
    path: str,
    *,
    check: PathCheck | None,
    raw: bool,
) -> dict[str, Any]:
    service = local_service(service) or service
    creature = await find_session_creature(service, session_id, name)
    if creature is None:
        raise WorkspaceFileError(
            "not_running", "Start this session to read files from its folder."
        )
    asked = {"creature_id": creature.creature_id, "path": path}
    where = {"creature": creature.creature_id}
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
