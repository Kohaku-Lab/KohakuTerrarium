"""Files named in the conversation of one creature, and its session's artifacts.

Paths come from chat text and inline UI blocks, so they are untrusted. The machine
that runs the creature resolves them, relative ones in its working directory, and
judges them for the caller: ``private_closed`` keeps the own data of
KohakuTerrarium closed, except for the caller's places ``here`` on this computer.
"""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.studio.attach.workspace.machine import (
    pace_from,
    readable_refusals,
    send_upload,
)
from kohakuterrarium.studio.attach.workspace.source import (
    FileSource,
    file_here,
    file_in_parts,
)
from kohakuterrarium.studio.node.sessions.here import is_creature_here
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import unheard_creature
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService
    from kohakuterrarium.terrarium.service.open_folders import CallerPlaces

# What a client may load to show it.
MAX_SHOWN_BYTES = 32 * 1024 * 1024


def _away_with(service: "TerrariumService", session_id: str, name: str) -> str:
    """The machine that is away with a creature, or with its whole session."""
    if not isinstance(service, MultiNodeTerrariumService):
        return ""
    if one := unheard_creature(service, name, session_id):
        return "" if one.connected else one.node
    return record_of(service).holder(session_id) or ""


async def _addressed(
    service: "TerrariumService", session_id: str, name: str
) -> tuple["TerrariumService", str, bool]:
    """The service to ask, the id of the creature, and whether it runs on this computer."""
    creature = await find_session_creature(service, session_id, name)
    if creature is None:
        if machine := _away_with(service, session_id, name):
            raise WorkspaceFileError(
                "away", f"These files are on {machine}, which is not connected"
            )
        raise WorkspaceFileError(
            "not_running", "Start this session to use the files of its folder."
        )
    found = creature.creature_id
    is_here = is_creature_here(service, found)
    return service, found, is_here


async def read_file(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    path: str,
    *,
    private_closed: bool = True,
    here: "CallerPlaces | None" = None,
) -> dict[str, Any]:
    """Read a text file for a creature, on the machine that runs it."""
    service, found, is_here = await _addressed(service, session_id, creature_id)
    args = {"creature_id": found, "path": path, "private_closed": private_closed}
    if is_here:
        args["here"] = here
    with readable_refusals("that machine"):
        return await service.node_call("files.creature_text", args, creature=found)


async def open_file(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    path: str,
    *,
    limit: int | None = None,
    within: str | None = None,
    private_closed: bool = True,
    here: "CallerPlaces | None" = None,
) -> FileSource:
    """A file's bytes for a creature; larger than ``limit`` is refused, and one that does
    not lie ``within`` a folder, when that is given (empty: the working directory)."""
    service, found, is_here = await _addressed(service, session_id, creature_id)
    args = {
        "creature_id": found,
        "path": path,
        "limit": limit,
        "private_closed": private_closed,
        **({} if within is None else {"within": within}),
    }
    if is_here:
        named = await service.node_call(
            "files.creature_find", {**args, "here": here}, creature=found
        )
        if not named.get("elsewhere"):
            found_here = Path(named["path"]), named["type"]
            return await asyncio.to_thread(file_here, *found_here)

    async def ask(offset: int, size: int) -> dict[str, Any]:
        with readable_refusals("that machine"):
            return await service.node_call(
                "files.creature_part",
                {**args, "offset": offset, "size": size},
                creature=found,
            )

    return await file_in_parts(ask, pace_from(service, found))


async def save_new_file(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    name: str,
    chunks: AsyncIterator[bytes],
    *,
    folder: str,
    private_closed: bool = True,
    here: "CallerPlaces | None" = None,
) -> dict[str, Any]:
    """Save a file under a new name in ``folder`` of the creature's working directory.

    The answer carries the ``path`` on the machine that runs the creature.
    """
    service, found, is_here = await _addressed(service, session_id, creature_id)
    args = {
        "creature_id": found,
        "name": name,
        "folder": folder,
        "private_closed": private_closed,
    }
    if is_here:
        args["here"] = here
    return await send_upload(
        service, "files.creature_save", args, chunks, creature=found
    )


async def undo_changes(
    service: "TerrariumService",
    session_id: str,
    creature_id: str,
    changes: list[dict[str, Any]],
    *,
    again: bool,
    texts: dict[str, str],
    private_closed: bool = True,
    here: "CallerPlaces | None" = None,
) -> dict[str, Any]:
    """Take back ``changes`` of a creature on its machine, or make them ``again``."""
    service, found, is_here = await _addressed(service, session_id, creature_id)
    args = {
        "creature_id": found,
        "changes": changes,
        "again": again,
        "texts": texts,
        "private_closed": private_closed,
    }
    if is_here:
        args["here"] = here
    with readable_refusals("that machine"):
        return await service.node_call("files.undo", args, creature=found)


async def undone_places(
    service: "TerrariumService", session_id: str, creature_id: str
) -> list[str]:
    """The places of a creature's changes that are taken back now."""
    service, found, _ = await _addressed(service, session_id, creature_id)
    with readable_refusals("that machine"):
        args = {"creature_id": found}
        return await service.node_call("files.undone", args, creature=found)
