"""The record of the files a conversation named, also after its text is gone."""

import os
import re
import weakref
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.core.known_files.reading import message_paths
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

#: How many paths are remembered, and how many of them a session keeps.
MAX_PATHS = 4000
MAX_KEPT = 1000
# How many files of one name are looked for on disk.
_MAX_ASKED = 50
_SHELL_DRIVE = re.compile(r"^/([A-Za-z])/")


def folded_name(text: str) -> str:
    """``text`` as the file system compares names, of the same length."""
    if os.name != "nt":
        return text
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in text)


def name_of(path: str) -> str:
    """The last part of a path, as :func:`folded_name` spells it."""
    return folded_name(path.replace("\\", "/").rpartition("/")[2])


class KnownFiles:
    """Files that tools were called with, showed or that somebody wrote about.

    ``messages`` gives the conversation and ``folder`` the working folder its relative
    paths start in; both are read when somebody asks. ``inherited`` holds what the
    creature above a sub-agent knows.
    """

    def __init__(
        self,
        messages: Callable[[], Sequence[Any]],
        folder: Callable[[], str | Path | None],
        inherited: "KnownFiles | None" = None,
    ) -> None:
        self._messages = messages
        self._folder = folder
        self._inherited = inherited
        #: Absolute path -> whether a tool was called with it; the newest last.
        self._paths: dict[str, bool] = {}
        self._read: dict[int, tuple[weakref.ref, int]] = {}

    @property
    def folder(self) -> Path | None:
        """The working folder now."""
        folder = self._folder()
        return Path(folder) if folder else None

    def read(self) -> None:
        """Take in the messages that are new or changed since the last time."""
        folder = self.folder
        if folder is None:
            return
        now: dict[int, tuple[weakref.ref, int]] = {}
        named: dict[str, bool] = {}
        for message in self._messages():
            size = len(message.content or "")
            known = self._read.get(id(message))
            if known is None or known[0]() is not message or known[1] != size:
                for path, used in message_paths(message):
                    named[path] = named.pop(path, False) or used
            now[id(message)] = (weakref.ref(message), size)
        self._read = now
        for path, used in named.items():
            self._add(path, used, folder)
        for path in list(self._paths)[: max(0, len(self._paths) - MAX_PATHS)]:
            del self._paths[path]

    def _add(self, path: str, used: bool, folder: Path) -> None:
        if os.name == "nt":
            path = _SHELL_DRIVE.sub(r"\1:/", path)
        try:
            full = os.path.normpath(folder / os.path.expanduser(path))
        except ValueError:
            return
        self._paths[full] = self._paths.pop(full, False) or used

    def names(self) -> list[str]:
        """The names of all known files, as :func:`folded_name` spells them."""
        self.read()
        above = self._inherited.names() if self._inherited is not None else ()
        return list(dict.fromkeys([*map(name_of, self._paths), *above]))

    def with_name(self, name: str) -> list[str]:
        """Known files that exist and are called ``name``: used ones first, then new ones."""
        self.read()
        wanted = name_of(name)
        paths = [path for path in reversed(self._paths) if name_of(path) == wanted]
        paths.sort(key=lambda path: not self._paths[path])
        found = [path for path in paths[:_MAX_ASKED] if os.path.isfile(path)]
        if self._inherited is not None:
            found += self._inherited.with_name(name)
        return list(dict.fromkeys(found))

    def rows(self) -> list[list[Any]]:
        """The newest paths as plain data for the session."""
        return [[path, used] for path, used in list(self._paths.items())[-MAX_KEPT:]]

    def load(self, rows: Any) -> None:
        """Take back what :meth:`rows` gave, as older than everything read since."""
        newer, self._paths = self._paths, dict(_valid(rows))
        for path, used in newer.items():
            self._paths[path] = self._paths.pop(path, False) or used


def _valid(rows: Any) -> Iterator[tuple[str, bool]]:
    for row in rows if isinstance(rows, Iterable) else ():
        if isinstance(row, (list, tuple)) and len(row) == 2 and isinstance(row[0], str):
            yield row[0], bool(row[1])


def _key(agent: Any) -> str:
    return f"{agent.config.name}:known_files"


def read_known_files(agent: Any) -> bool:
    """Take in what the messages of ``agent`` name before their text is shortened."""
    known = getattr(agent, "known_files", None)
    if not isinstance(known, KnownFiles):
        return False
    known.read()
    return True


def keep_known_files(agent: Any) -> None:
    """:func:`read_known_files`, and keep the files in the session too."""
    if not read_known_files(agent):
        return
    store = getattr(agent, "session_store", None)
    if store is None:
        return
    try:
        store.state[_key(agent)] = agent.known_files.rows()
    except Exception as e:  # noqa: BLE001 - a running agent still knows them
        logger.warning("Known files not saved", error=str(e))


def load_known_files(agent: Any) -> None:
    """Take back the files that the agent's session kept."""
    try:
        rows = agent.session_store.state.get(_key(agent))
    except KeyError:
        return
    agent.known_files.load(rows or [])


__all__ = [
    "KnownFiles",
    "folded_name",
    "keep_known_files",
    "load_known_files",
    "name_of",
    "read_known_files",
]
