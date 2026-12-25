"""Read the files that a session or a pearl shows, to keep them with a copy of it.

They are read where the creature runs, or in the folder it worked in, as far as the caller
may read there. The copy keeps each as the artifact ``carried_name`` of its path.
"""

import asyncio
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.records.artifacts import (
    artifacts_folder,
    carried_file,
    carried_name,
)
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.attach.workspace.scoped import MAX_SHOWN_BYTES, open_file
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.studio.node.files import access
from kohakuterrarium.studio.node.files.conversation import resolve_from
from kohakuterrarium.studio.persistence.artifact_source import artifact_source
from kohakuterrarium.studio.sessions.deleting import is_connected
from kohakuterrarium.studio.sessions.giving.reach import Reach
from kohakuterrarium.studio.sessions.giving.shown import (
    files_of_session,
    files_shown,
)
from kohakuterrarium.studio.sessions.pearls.copies import owner_of
from kohakuterrarium.studio.sessions.pearls.reading import bytes_of, running_as
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_WHOLE = re.compile(r"[\\/]|[A-Za-z]:|~[\\/]")
_SHOWN = ("image/", "video/")


@dataclass
class Along:
    """Files by their artifact name: a path of this computer, or what is in it.

    ``away`` is a machine that has more of them and is not connected.
    """

    files: dict[str, Path | bytes] = field(default_factory=dict)
    away: str = ""


async def files_along(
    service: Any, path: Path, shown: Mapping[str, Iterable[str]], reach: Reach
) -> Along:
    """The files that the creatures of the session at ``path`` name in ``shown``.

    One that is not there stays out, as it is not shown to the giver either.
    """
    along = Along()
    for creature, names in shown.items():
        if not (names := sorted(set(names))):
            continue
        place = await _place(service, path, creature, reach)
        for name in names:
            source = None
            try:
                source = await place.open(name)
            except WorkspaceFileError as exc:
                if exc.code == "away":
                    along.away = place.machine
            except (KTError, OSError, ValueError, KeyError) as exc:
                logger.info("a shown file was not read", file=name, error=str(exc))
            if source is None:
                source = await asyncio.to_thread(_came_along, path, name)
            if source is None or not source.media_type.startswith(_SHOWN):
                continue
            if source.size <= MAX_SHOWN_BYTES:
                held = source.path or await bytes_of(source)
                along.files[carried_name(name)] = held
    return along


async def files_along_session(service: Any, path: Path, reach: Reach) -> Along:
    """The files that the answers and the pearls of the session at ``path`` show."""
    shown, pearls = await asyncio.to_thread(files_of_session, path)
    for creature, version in pearls:
        try:
            source = await artifact_source(service, path, version["artifact"])
            text = (await bytes_of(source)).decode("utf-8", "ignore") if source else ""
        except (KTError, OSError) as exc:
            logger.info("a pearl was not read", error=str(exc))
            continue
        shown[creature] |= files_shown(version["kind"], text, version.get("data"))
    return await files_along(service, path, shown, reach)


@dataclass(frozen=True)
class _Place:
    """Where one creature has its files; ``running`` names it while it runs."""

    service: Any
    reach: Reach
    running: dict[str, str] | None
    folder: str
    machine: str

    async def open(self, name: str) -> FileSource | None:
        closed = self.reach.private_closed
        if self.running is not None:
            return await open_file(
                self.service,
                self.running["session"],
                self.running["creature"],
                name,
                limit=MAX_SHOWN_BYTES,
                private_closed=closed,
                here=self.reach.here,
            )
        if not _WHOLE.match(name):
            if not self.folder:
                return None
            name = f"{self.folder}/{name}"
        if not self.machine:
            return await asyncio.to_thread(self._here, name)
        if not is_connected(self.service, self.machine):
            raise WorkspaceFileError("away", f"{self.machine} is not connected")
        return await NodeFiles(self.service, self.machine, private_closed=closed).open(
            name
        )

    def _here(self, name: str) -> FileSource | None:
        found = resolve_from(Path(self.folder), name)
        access.checker(self.reach.private_closed, here=self.reach.here)(found)
        return file_here(found) if found.is_file() else None


async def _place(service: Any, path: Path, creature: str, reach: Reach) -> _Place:
    running = await running_as(service, path, creature)
    meta = await asyncio.to_thread(read_session_meta, path, keys=("pwd",))
    machine = await asyncio.to_thread(owner_of, path)
    return _Place(service, reach, running, str(meta.get("pwd") or ""), machine)


def _came_along(path: Path, name: str) -> FileSource | None:
    """The file ``name`` as it came with an earlier copy or from another machine."""
    found = carried_file(artifacts_folder(path), name)
    return file_here(found) if found else None


__all__ = ["Along", "files_along", "files_along_session"]
