"""The files of a creature that works where its server is, for a terminal on another computer:
completing ``@`` paths, saying where a named file is, and bringing attached files there.
"""

import asyncio
import base64
import time
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.given.part import part_of
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.terminal.ktui.format import size_text
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.shell.attach import (
    completions,
    file_words,
    place_part,
)

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.proxies import RemoteAgent

# a folder that was listed is not asked for again for so many seconds
KEPT_SECONDS = 10.0
# what does not fit into this with one message is saved in the creature's folder
INLINE_BYTES = 10 * 1024 * 1024

Entry = tuple[str, bool, str]


class RemoteFiles:
    def __init__(self, agent: "RemoteAgent") -> None:
        self._agent = agent
        self._listed: dict[str, tuple[float, list[Entry]]] = {}

    @property
    def folder(self) -> PurePath:
        """The creature's folder, a path of its own machine."""
        written = self._agent.pwd
        kind = PurePosixPath if written.startswith("/") else PureWindowsPath
        return kind(written)

    async def _entries(self, folder: PurePath) -> list[Entry]:
        """Name, whether it is a folder, and size of what is in ``folder``."""
        session, where = self._agent.session, str(folder)
        at, listed = self._listed.get(where, (0.0, []))
        if at and time.monotonic() - at < KEPT_SECONDS:
            return listed
        query = {"root": where, "depth": 1}
        creature = session.creatures.get(self._agent.creature_id)
        if creature is not None and creature.home != HOST_NODE:
            query["node"] = creature.home
        tree = await session.get("/api/files/tree", **query) or {}
        listed = [
            (
                str(one["name"]),
                folder_,
                "" if folder_ else size_text(one.get("size") or 0),
            )
            for one in tree.get("children") or []
            for folder_ in [one.get("type") == "directory"]
        ]
        self._listed[where] = (time.monotonic(), listed)
        return listed

    async def suggestions(self, query: str) -> list[dict]:
        """What completes ``query``, as ``path_suggestions`` has it for files here."""
        folder = query.replace("\\", "/").rpartition("/")[0]
        try:
            entries = await self._entries(self.folder / folder)
        except RemoteError:
            return []
        return completions(entries, query)

    async def _is_file(self, path: PurePath) -> bool:
        """Whether there is such a file; asked again while the server is not reached."""
        try:
            entries = await self._agent.session.surely(
                lambda: self._entries(path.parent)
            )
        except RemoteError:
            return False
        return any(name == path.name and not folder for name, folder, _ in entries)

    async def _on_its_machine(self, part: dict, room: int) -> tuple[dict, int]:
        """An attached file as the creature gets it, and how much of ``room`` it took: by
        its bytes while they fit, else by a path of the creature's machine."""
        file = part.get("file") if part.get("type") == "file" else None
        if not file or file.get("is_inline") or not file.get("path"):
            return part, 0
        session, path = self._agent.session, Path(file["path"])
        size = path.stat().st_size
        if size > room:
            there = await session.surely(
                lambda: session.upload(self._agent.creature_id, path)
            )
            return {**part, "file": {**file, "path": there}}, 0
        given = await asyncio.to_thread(part_of, path)
        if isinstance(given, ImagePart):
            return given.to_dict(), size
        data = base64.b64encode(await asyncio.to_thread(path.read_bytes))
        held = {"data_base64": data.decode("ascii"), "is_inline": True}
        return {
            **part,
            "file": {"name": file["name"], "mime": file["mime"], **held},
        }, size

    @staticmethod
    def needed(content: Any) -> bool:
        """Whether :meth:`brought` has to ask the server something about ``content``."""
        if isinstance(content, str):
            return any(True for _ in file_words(content))
        return any(
            (part.get("type") == "file" and not part["file"].get("is_inline"))
            or any(True for _ in file_words(str(part.get("text") or "")))
            for part in content
        )

    async def brought(self, content: Any) -> Any:
        """A message with its attached files on the creature's machine and the places of the
        files it names with ``@``."""
        parts = [{"type": "text", "text": content}] if isinstance(content, str) else []
        room = INLINE_BYTES
        for part in content if not parts else ():
            given, taken = await self._on_its_machine(part, room)
            parts.append(given)
            room -= taken
        places: list[PurePath] = []
        for part in list(parts):
            for word in file_words(str(part.get("text") or "")):
                path = self.folder / word
                if path not in places and await self._is_file(path):
                    places.append(path)
        if not places and isinstance(content, str):
            return content
        return parts + [place_part(path, self.folder).to_dict() for path in places]
