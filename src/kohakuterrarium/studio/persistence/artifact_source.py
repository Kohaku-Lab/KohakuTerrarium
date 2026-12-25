"""An artifact of a session that a worker recorded, from the copy here or its machine."""

import asyncio
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    ArtifactDeletedError,
    NotFoundError,
    WorkspaceFileError,
)
from kohakuterrarium.session.machines.holder import MACHINE_KEYS, workers_of
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    resolve_artifact_file,
    was_deleted,
)
from kohakuterrarium.studio.attach.workspace.machine import pace_from
from kohakuterrarium.studio.attach.workspace.source import (
    FileSource,
    file_here,
    file_in_parts,
)
from kohakuterrarium.studio.persistence.kept_copy import copy_of_connected
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.service.service import TerrariumService


async def pearl_source(
    service: TerrariumService, creature_id: str, pearl_id: str, version_id: str
) -> FileSource | None:
    """The content file of a pearl's version, of a creature on a connected machine.

    ``None`` for a creature that runs here, and when only the machine can tell which
    file it is.
    """
    copy = await copy_of_connected(service, creature_id)
    if copy is None:
        return None
    version = await copy.pearl_version(pearl_id, version_id)
    if version is None:
        # Made so recently that the copy does not say it yet.
        listed = await service.list_pearls(creature_id)
        version = _named(listed, pearl_id, version_id)
    if version is None:
        return None
    source = await artifact_source(service, copy.path, version["artifact"])
    return source and replace(source, media_type=version["media_type"])


async def artifact_source(
    service: TerrariumService, saved: Path, name: str
) -> FileSource | None:
    """The artifact ``name`` of the session at ``saved``, from here or its machine."""

    def held() -> FileSource | None:
        try:
            found = resolve_artifact_file(artifacts_folder(saved), name)
        except ArtifactDeletedError:
            raise
        except NotFoundError:
            return None
        return file_here(found)

    here = await asyncio.to_thread(held)
    return here or await from_its_machine(service, saved, name)


def _named(
    listed: dict[str, Any], pearl_id: str, version_id: str
) -> dict[str, Any] | None:
    for pearl in listed["pearls"]:
        for version in pearl["versions"]:
            if pearl["pearl_id"] == pearl_id and version_id in version["ids"]:
                return version
    return None


def _machines(saved: Path, name: str) -> list[str]:
    """The workers that may have the artifact ``name`` of a session (blocking).

    None once the user deleted it.
    """
    if was_deleted(artifacts_folder(saved), name):
        return []
    return workers_of(read_session_meta(saved, keys=MACHINE_KEYS))


async def from_its_machine(
    service: TerrariumService, saved: Path, name: str
) -> FileSource | None:
    """An artifact that has not reached this server, from a machine that ran the session.

    ``None`` when none of them has it. Raises when one that may is not connected.
    """
    if not hasattr(service, "connected_nodes"):
        return None
    session_id = normalize_session_stem(saved)
    away = ""
    for node in await asyncio.to_thread(_machines, saved, name):
        if node not in service.connected_nodes():
            away = away or node
            continue
        ask = partial(_ask, service, node, session_id, name)
        try:
            return await file_in_parts(ask, pace_from(service, node))
        except NotFoundError:
            continue
    if away:
        raise WorkspaceFileError(
            "away", f"This file is on {away}, which is not connected"
        )
    return None


async def _ask(
    service: TerrariumService,
    node: str,
    session_id: str,
    name: str,
    offset: int,
    size: int,
) -> dict[str, Any]:
    args = {"session_id": session_id, "name": name, "offset": offset, "size": size}
    return await service.node_call("files.session_part", args, node=node)


__all__ = ["artifact_source", "from_its_machine", "pearl_source"]
