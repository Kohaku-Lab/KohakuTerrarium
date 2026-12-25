"""Read one pearl of a saved session, without starting anything."""

import asyncio
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.pearls.read import version_detail
from kohakuterrarium.session.pearls.record import PICTURES
from kohakuterrarium.session.pearls.shelf import (
    pearl_of_file,
    pearl_stamp,
    version_of_file,
)
from kohakuterrarium.studio.attach.workspace.source import FileSource
from kohakuterrarium.studio.node.sessions.here import paths_here, session_of_creature
from kohakuterrarium.studio.persistence.artifacts.kept_copy import KeptCopy, copy_from
from kohakuterrarium.studio.persistence.artifacts.source import artifact_source
from kohakuterrarium.studio.persistence.resume.running import where_running
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.pearls.copies import away_machine, owner_of
from kohakuterrarium.terrarium.multi_node.routing import creature_graph_id, creatures_in

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo


async def pearl_of(
    service: Any, path: Path, creature: str, pearl_id: str
) -> dict[str, Any]:
    """A pearl with its versions, by the names the session at ``path`` records.

    ``running`` is where its creature runs now, else None; ``machine`` the one that
    goes on with the session, and ``away`` says that it is not connected.
    """
    found = await asyncio.to_thread(pearl_of_file, path, creature, pearl_id)
    running = await running_as(service, path, found["creature"])
    away = "" if running else await away_machine(service, path)
    machine = await asyncio.to_thread(owner_of, path)
    return found | {"running": running, "machine": machine, "away": bool(away)}


async def running_as(service: Any, path: Path, creature: str) -> dict[str, str] | None:
    """The ``session`` and ``creature`` ids of a creature of the session at ``path`` that runs."""
    if (found := await where_running(service, path)) is None:
        return None

    def called(creatures: Iterable["CreatureInfo"]) -> "list[CreatureInfo]":
        return [o for o in creatures if creature in (o.name, *o.former_names)]

    for one in called(await creatures_in(service, {found[0]}, called)):
        return {"session": found[0], "creature": one.creature_id}
    return None


async def saved_as(
    service: Any, node: str, creature_id: str, copy: KeptCopy | None
) -> dict[str, str]:
    """The ``session`` and ``creature`` that :func:`pearl_of` finds its pearls by.

    Each machine of a team has a file of its own. ``copy`` is the one kept of a
    machine that is away, else the creature runs on ``node``.
    """
    here = session_of_creature(service, creature_id)
    if here is not None:
        path = paths_here(service).get(here)
        name = (await service.get_creature_info(creature_id)).name
    else:
        if copy is None:
            graph_id = await creature_graph_id(service, creature_id)
            copy = await copy_from(service, node, graph_id, creature_id)
        path, name = (copy.path, copy.record_key) if copy else (None, "")
    if path is None:
        raise NotFoundError("This session is not saved.")
    return {"session": normalize_session_stem(path), "creature": name}


async def pearl_text_of(
    service: Any, path: Path, creature: str, pearl_id: str, version_id: str
) -> dict[str, Any]:
    """One version: its text, a page's data and saved state, or image facts."""
    asked = path, creature, pearl_id, version_id
    pearl, version = await asyncio.to_thread(version_of_file, *asked)
    content = b""
    if pearl["kind"] not in PICTURES:
        content = await bytes_of(await source_of(service, path, version))
    return version_detail(pearl, version, content)


async def pearl_file_of(
    service: Any, path: Path, creature: str, pearl_id: str, version_id: str
) -> FileSource:
    """The content file of one version."""
    asked = path, creature, pearl_id, version_id
    _, version = await asyncio.to_thread(version_of_file, *asked)
    source = await source_of(service, path, version)
    return replace(source, media_type=version["media_type"])


async def source_of(service: Any, path: Path, version: dict[str, Any]) -> FileSource:
    """The content of a version, from here or the machine of its session."""
    source = await artifact_source(service, path, version["artifact"])
    if source is None:
        raise NotFoundError("The content of this version is not in the session.")
    return source


async def bytes_of(source: FileSource) -> bytes:
    """All that ``source`` holds."""
    if source.path is not None:
        return await asyncio.to_thread(source.path.read_bytes)
    return b"".join([part async for part in source.read(0, source.size)])


async def stamp_of(service: Any, path: Path | None, creature: str, pearl_id: str):
    """Something that differs once :func:`pearl_of` answers differently."""
    if path is None:
        return None
    return [
        await asyncio.to_thread(pearl_stamp, path, creature, pearl_id),
        await where_running(service, path),
        await away_machine(service, path),
    ]


__all__ = [
    "bytes_of",
    "pearl_file_of",
    "pearl_of",
    "pearl_text_of",
    "running_as",
    "saved_as",
    "source_of",
    "stamp_of",
]
