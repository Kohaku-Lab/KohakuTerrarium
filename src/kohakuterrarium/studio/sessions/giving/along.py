"""Read the files that a session or a pearl shows, to keep them with a copy of it.

They are read where the creature runs, or in the folder it worked in, as far as the caller
may read there. The copy keeps each as the artifact ``carried_name`` of its path.
"""

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError, WorkspaceFileError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.llm.media.stored import (
    artifacts_folder,
    carried_file,
    carried_name,
)
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.attach.workspace.scoped import MAX_SHOWN_BYTES, open_file
from kohakuterrarium.studio.attach.workspace.source import FileSource, file_here
from kohakuterrarium.studio.node.files import access
from kohakuterrarium.studio.node.files.conversation import resolve_from
from kohakuterrarium.studio.persistence.artifacts.source import artifact_source
from kohakuterrarium.studio.persistence.giving.files import (
    data_with_places,
    leads_out,
    place_below,
    with_place,
)
from kohakuterrarium.studio.persistence.resume.folders import (
    require_here,
    saved_folder_of,
    saved_place_of,
    worked_elsewhere,
)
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

    ``places`` says for each creature which names in the data of its pages the copy writes
    in another way, and how. ``missing`` are pictures that pearls name and that were not
    found, and ``away`` is a machine that has more of them and is not connected.
    ``outside`` names those that are not from the folder of their creature.
    """

    files: dict[str, Path | bytes] = field(default_factory=dict)
    places: dict[str, dict[str, str]] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    outside: list[str] = field(default_factory=list)
    away: str = ""


async def files_along_session(
    service: Any, path: Path, reach: Reach, *, only_look: bool = False
) -> Along:
    """The files that the answers and the pearls of the session at ``path`` show.

    A pearl that is written in another way in the copy is among them. With ``only_look``
    those of other machines are found but not fetched.
    """
    taken = Taken(service, path, reach, only_look=only_look)
    said, pearls = await asyncio.to_thread(files_of_session, path)
    for creature, names in said.items():
        for name in sorted(names):
            await taken.take(creature, name, name)
    for creature, version in pearls:
        try:
            source = await artifact_source(service, path, version["artifact"])
            content = await bytes_of(source) if source else b""
        except (KTError, OSError) as exc:
            logger.info("a pearl was not read", error=str(exc))
            continue
        told = await taken.pearl(
            creature, version["kind"], content, version.get("data")
        )
        if told != content:
            taken.along.files[version["artifact"]] = told
    return taken.along


class Taken:
    """What goes ``along`` with a copy of the session at ``path``, file by file.

    Without a ``service`` nothing runs and no machine is connected.
    """

    def __init__(
        self, service: Any, path: Path, reach: Reach, *, only_look: bool = False
    ) -> None:
        self.along = Along()
        self._only_look = only_look
        self._service, self._path, self._reach = service, path, reach
        self._places: dict[str, _Place] = {}
        self._found: dict[tuple[str, str], bool] = {}
        self._away: set[str] = set()

    async def pearl(self, creature: str, kind: str, content: bytes, data: Any) -> bytes:
        """Take the pictures that one version shows; its text as the copy has it.

        That names a picture of the working folder by its path there, not by the whole;
        so does its ``data`` with the ``places`` of what goes along.
        """
        for one in files_shown(kind, content.decode("utf-8", "ignore"), data):
            below = None
            if _WHOLE.match(one.path):
                below = place_below((await self._place(creature)).folder, one.path)
            if await self.take(creature, one.path, below or one.path):
                if below:
                    told = with_place(content, one.written, below)
                    place = {one.written: below}
                    if data_with_places(data, place) != data:
                        self.along.places.setdefault(creature, {}).update(place)
                    elif told == content:
                        # Written in a way that is not found again: its path stays.
                        await self.take(creature, one.path, one.path)
                    content = told
            elif one.path not in self._away and one.path not in self.along.missing:
                self.along.missing.append(one.path)
        return content

    async def take(self, creature: str, name: str, kept: str) -> bool:
        """Keep the file ``name`` of ``creature`` for the path ``kept``, if it is there."""
        if (asked := (creature, kept)) not in self._found:
            place = await self._place(creature)
            content = await self._read(place, name)
            self._found[asked] = content is not None
            if content is not None:
                files, as_name = self.along.files, carried_name(kept)
                if files.get(as_name, content) != content:
                    # Another creature has another file there.
                    as_name = carried_name(kept, creature)
                files[as_name] = content
        return self._found[asked]

    async def _place(self, creature: str) -> "_Place":
        if creature not in self._places:
            asked = self._service, self._path, creature, self._reach
            self._places[creature] = await _place(*asked)
        return self._places[creature]

    async def _read(self, place: "_Place", name: str) -> Path | bytes | None:
        """What a copy shows for ``name``; None for what the giver does not see either."""
        source, outside, unknown = None, False, False
        try:
            source = await place.open(name)
            outside = bool(source) and await asyncio.to_thread(
                place.leads_out, name, source
            )
        except WorkspaceFileError as exc:
            if exc.code == "away" and (where := place.at or place.machine):
                self.along.away = where
                self._away.add(name)
            elif exc.code == "away":
                unknown = True
        except (KTError, OSError, ValueError, KeyError) as exc:
            logger.info("a shown file was not read", file=name, error=str(exc))
        if source is None:
            source = await asyncio.to_thread(
                _came_along, self._path, name, place.creature
            )
        if source is None and unknown and name not in self.along.missing:
            self.along.missing.append(name)
        if source is None or not source.media_type.startswith(_SHOWN):
            return None
        if source.size > MAX_SHOWN_BYTES:
            return None
        if outside and name not in self.along.outside:
            self.along.outside.append(name)
        if source.path is not None or self._only_look:
            return source.path or b""
        return await bytes_of(source)


@dataclass(frozen=True)
class _Place:
    """Where one creature has its files; ``running`` names it while it runs."""

    service: Any
    reach: Reach
    path: Path
    creature: str
    running: dict[str, str] | None
    folder: str
    machine: str
    # What the other computer is called at which only its tools work.
    at: str = ""
    # It worked at another one before: which of its files are of here is not sure.
    moved: bool = False

    async def open(self, name: str) -> FileSource | None:
        closed = self.reach.private_closed
        if self.moved and not self.at:
            await asyncio.to_thread(require_here, self.path, self.creature, name)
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
        await asyncio.to_thread(require_here, self.path, self.creature, name)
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

    def leads_out(self, name: str, source: FileSource) -> bool:
        """Whether ``source``, found as ``name``, is not from the folder, or may not be
        the file that was meant (blocking)."""
        if self.moved and not self.at:
            return True
        if self.folder and source.path is not None and not self.machine:
            folder = Path(self.folder).resolve()
            return not source.path.resolve().is_relative_to(folder)
        return leads_out(self.folder, name)

    def _here(self, name: str) -> FileSource | None:
        found = resolve_from(Path(self.folder), name)
        access.checker(self.reach.private_closed, here=self.reach.here)(found)
        return file_here(found) if found.is_file() else None


async def _place(service: Any, path: Path, creature: str, reach: Reach) -> _Place:
    running = await running_as(service, path, creature) if service else None
    folder = await asyncio.to_thread(saved_folder_of, path, creature)
    if not folder:
        meta = await asyncio.to_thread(read_session_meta, path, keys=("pwd",))
        folder = str(meta.get("pwd") or "")
    machine = await asyncio.to_thread(owner_of, path)
    text = await asyncio.to_thread(saved_place_of, path, creature)
    at = parse_place(text).label if text else ""
    moved = await asyncio.to_thread(worked_elsewhere, path, creature)
    return _Place(service, reach, path, creature, running, folder, machine, at, moved)


def _came_along(path: Path, name: str, creature: str) -> FileSource | None:
    """The file ``name`` as it came with an earlier copy or from another machine."""
    found = carried_file(artifacts_folder(path), name, creature)
    return file_here(found) if found else None


__all__ = ["Along", "Taken", "files_along_session"]
