"""The files of a creature that works on another computer than this terminal: completing ``@`` paths, saying where a named file is, and bringing attached files there."""

import asyncio
import base64
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING, Any, TypeVar
from weakref import WeakKeyDictionary

from kohakuterrarium.core.given.part import part_of
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import KTError
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.node.at_place.files import PIECE, ask_page, save
from kohakuterrarium.terminal.ktui.format import size_text
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.shell.named import (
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

T = TypeVar("T")
Entry = tuple[str, bool, str]


class FilesElsewhere:
    """Subclasses say how the other computer is asked."""

    def __init__(self) -> None:
        self._listed: dict[str, tuple[float, list[Entry]]] = {}

    @property
    def folder(self) -> PurePath:
        """The creature's folder, a path of the computer it works on."""
        written = self._pwd()
        kind = PurePosixPath if written.startswith("/") else PureWindowsPath
        return kind(written)

    def _pwd(self) -> str:
        raise NotImplementedError

    async def _tree(self, root: str) -> dict[str, Any]:
        """What is in the folder ``root``, as the server lists it; raises
        :class:`RemoteError`."""
        raise NotImplementedError

    async def _upload(self, path: Path) -> str:
        """Bring a file of this computer there; its path there."""
        raise NotImplementedError

    async def _surely(self, call: Callable[[], Awaitable[T]]) -> T:
        """What ``call`` returns; a server that is not reached is asked again."""
        return await call()

    async def _entries(self, folder: PurePath) -> list[Entry]:
        """Name, whether it is a folder, and size of what is in ``folder``."""
        where = str(folder)
        at, listed = self._listed.get(where, (0.0, []))
        if at and time.monotonic() - at < KEPT_SECONDS:
            return listed
        tree = await self._tree(where)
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
            entries = await self._surely(lambda: self._entries(path.parent))
        except RemoteError:
            return False
        return any(name == path.name and not folder for name, folder, _ in entries)

    async def _on_its_machine(self, part: dict, room: int) -> tuple[dict, int]:
        """An attached file as the creature gets it, and how much of ``room`` it took: by
        its bytes while they fit, else by a path of the creature's machine."""
        file = part.get("file") if part.get("type") == "file" else None
        if not file or file.get("is_inline") or not file.get("path"):
            return part, 0
        path = Path(file["path"])
        size = path.stat().st_size
        if size > room:
            there = await self._surely(lambda: self._upload(path))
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


class RemoteFiles(FilesElsewhere):
    """Those of a creature of a server, asked through it."""

    def __init__(self, agent: "RemoteAgent") -> None:
        super().__init__()
        self._agent = agent

    def _pwd(self) -> str:
        return self._agent.pwd

    async def _tree(self, root: str) -> dict[str, Any]:
        session = self._agent.session
        query = {"root": root, "depth": 1}
        creature = session.creatures.get(self._agent.creature_id)
        if creature is not None and creature.home != HOST_NODE:
            query["node"] = creature.home
        if (place := self._agent.works_at) is not None:
            query["place"] = place["base"]
        return await session.get("/api/files/tree", **query) or {}

    async def _upload(self, path: Path) -> str:
        return await self._agent.session.upload(self._agent.creature_id, path)

    async def _surely(self, call: Callable[[], Awaitable[T]]) -> T:
        return await self._agent.session.surely(call)


class FilesAtPlace(FilesElsewhere):
    """Those of a creature of this program whose tools work at another place."""

    def __init__(self, agent: Any) -> None:
        super().__init__()
        self._agent = agent

    def _pwd(self) -> str:
        return self._agent.hands.folder

    async def _tree(self, root: str) -> dict[str, Any]:
        try:
            return await ask_page(self._agent.hands, "tree", root=root, depth=1)
        except KTError as exc:
            raise RemoteError(str(exc)) from exc

    async def _upload(self, path: Path) -> str:
        there = str(self.folder / path.name)

        async def pieces() -> AsyncIterator[bytes]:
            with path.open("rb") as file:
                while piece := await asyncio.to_thread(file.read, PIECE):
                    yield piece

        await save(self._agent.hands, there, pieces())
        return there


def files_of(agent: Any) -> FilesElsewhere | None:
    """The files of a creature that works on another computer; None for this one."""
    if hands_of(agent) is None:
        return getattr(agent, "files", None)
    kept = _AT_PLACES.get(agent)
    if kept is None:
        kept = _AT_PLACES[agent] = FilesAtPlace(agent)
    return kept


_AT_PLACES: WeakKeyDictionary[Any, FilesAtPlace] = WeakKeyDictionary()
