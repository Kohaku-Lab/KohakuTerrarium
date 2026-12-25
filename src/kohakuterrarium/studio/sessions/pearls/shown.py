"""The pictures of the working folder that pearls show, taken along with a copy."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.session.pearls.shelf import texts_of_file
from kohakuterrarium.studio.attach.workspace.source import FileSource
from kohakuterrarium.studio.persistence.giving.files import (
    kept_as,
    pictures_shown,
    place_below,
    with_place,
)
from kohakuterrarium.studio.sessions.pearls.reading import bytes_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Finds a file by the creature in whose folder it is and the name a pearl has for it:
# its place there and its bytes.
Find = Callable[[str, str], Awaitable[tuple[str, FileSource] | None]]


class Shown:
    """What was found: ``files``, artifacts by their names, and the names of the rest."""

    def __init__(self, find: Find) -> None:
        self._find = find
        self._places: dict[tuple[str, str], str | None] = {}
        self.files: dict[str, bytes | Path] = {}

    @property
    def missing(self) -> tuple[str, ...]:
        gone = (name for (_, name), place in self._places.items() if place is None)
        return tuple(dict.fromkeys(gone))

    async def look(self, creature: str, kind: str, content: bytes, data: Any) -> bytes:
        """Find the pictures of one version; its text as it shows them in the copy.

        One that only ``data`` names by a whole path stays: the copy could not find it.
        """
        text = content.decode("utf-8", "ignore")
        for name in pictures_shown(kind, text, data):
            asked = creature, name
            if asked not in self._places:
                findable = name in text or place_below("", name) is not None
                self._places[asked] = await self._take(*asked) if findable else None
            if place := self._places[asked]:
                content = with_place(content, name, place)
        return content

    async def _take(self, creature: str, name: str) -> str | None:
        """Take one picture along; its place, if the giver may read it."""
        try:
            if (found := await self._find(creature, name)) is None:
                return None
            place, source = found
            content = source.path or await bytes_of(source)
        except Exception as exc:  # noqa: BLE001 - the giver is told what is missing
            logger.debug("A picture of a pearl was not read", path=name, error=str(exc))
            return None
        self.files[kept_as(creature, place)] = content
        return place


async def shown_in_session(path: Path, find: Find) -> Shown:
    """The pictures that the pearls of the session at ``path`` show, in every version.

    A text that names one by a whole path is among the files too, with its place.
    """
    shown = Shown(find)
    for creature, version, content in await asyncio.to_thread(texts_of_file, path):
        said = version["kind"], content, version.get("data")
        told = await shown.look(creature, *said)
        if told != content:
            shown.files[version["artifact"]] = told
    return shown


__all__ = ["Find", "Shown", "shown_in_session"]
