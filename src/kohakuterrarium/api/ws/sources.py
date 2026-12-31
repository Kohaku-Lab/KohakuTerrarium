"""What a list is made of, as marks that tell whether it can be another without reading it."""

import asyncio
import math
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.dependencies import is_operator
from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.deps import get_node
from kohakuterrarium.api.link.keys import links_path
from kohakuterrarium.api.routes.own_node import state_now
from kohakuterrarium.api.routes.persistence.lists.coming_rows import (
    is_restoring,
    names_open_elsewhere,
)
from kohakuterrarium.packages.in_use import times_forgotten
from kohakuterrarium.packages.walk import packages_fingerprint
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.studio.identity.changed import settings_stamp
from kohakuterrarium.studio.identity.ui_prefs import ui_prefs_path
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.studio.persistence.projects import projects_path
from kohakuterrarium.studio.sessions.live import registry_file
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import Look, is_dir, one_look, stat_of
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import moment

newer_stamp = deferred("kohakuterrarium.packages.installed.newer:stamp")

logger = get_logger(__name__)

# What the creatures of this computer are and do, and what was asked of the server.
RUNS = "runs"
# The session files, and what the lists know of them.
SAVED = "saved"
# The projects, and what is pinned or put away.
PROJECTS = "projects"
# What was set for every browser of the user, and in the settings of KT.
PREFS = "prefs"
SETTINGS = "settings"
PACKAGES = "packages"
# The keys and invitations of outside agents.
LINKS = "links"
# Which of the folders that the caller's lists name are there.
FOLDERS = "folders"
# What came of the sessions that broke off: still to come back, failed, open elsewhere.
BROKEN_OFF = "broken off"
# How the process of the creatures is, and whether the disk is full.
PROCESS = "process"

_LOG = "-wal"


def runs_mark(service: TerrariumService, asked: Any) -> Any:
    """Another value once something may run otherwise; None where nobody tells that.

    That is so while other machines are connected, or a request is worked on.
    """
    directory = directory_of(service)
    if directory is None or not directory.is_current or asked.waits:
        return None
    if service.connected_nodes():
        return None
    return id(directory), directory.stirs


def _files_in(folder: Path) -> list[tuple[str, int, int]]:
    """Name, size and time of every file; blocks.

    The listing of Windows may lag behind for a file in use, so that one is looked at
    itself: it has a log beside it.
    """
    try:
        with os.scandir(folder) as entries:
            found = {one.name: one for one in entries}
    except OSError:
        return []
    rows = []
    for name, entry in sorted(found.items()):
        in_use = name.endswith(_LOG) or name + _LOG in found
        try:
            stat = os.stat(entry.path) if in_use else entry.stat()
        except OSError:
            continue
        rows.append((name, stat.st_size, stat.st_mtime_ns))
    return rows


def saved_mark(folders: SessionFolders) -> Any:
    """Another value once a session file or a row of the index is another; blocks."""
    index = folders.index(ready=False)
    places = [one for own in index.folders for one in (own, own / MIRROR_FOLDER)]
    return index.revisions, [_files_in(folder) for folder in places]


def _stamp_of(path: Path) -> Any:
    stat = stat_of(path)
    return stat and (stat.st_mtime_ns, stat.st_size), path.name


@dataclass
class Shown:
    """What the caller's lists named last, for the marks of what no file tells."""

    # By kind the folders of this computer.
    folders: dict[str, set[str]] = field(default_factory=dict)
    broken_off: set[str] = field(default_factory=set)


def _missing(caller: Any) -> set[str]:
    named = set().union(*caller.shown.folders.values())
    return {folder for folder in named if not is_dir(folder)}


def _broken_off(caller: Any) -> Any:
    known = registry_file()
    files = known, known.with_name(known.name + _LOG)
    return (
        is_restoring(caller.websocket.app),
        [_stamp_of(file) for file in files],
        names_open_elsewhere(caller.folders, caller.shown.broken_off),
    )


def choice_files(caller: Any) -> list[Path]:
    """Where it stands what the caller's own account said about asking before changes."""
    keeper = getattr(caller.service(), "host_settings", None)
    return [] if keeper is None else [keeper.choice_file()]


def _packages() -> Any:
    return packages_fingerprint(), newer_stamp(), times_forgotten()


# From the caller, another value once the source is another; these block.
_BLOCKING: dict[str, Callable[[Any], Any]] = {
    SAVED: lambda caller: saved_mark(caller.folders),
    PROJECTS: lambda caller: _stamp_of(projects_path(caller.user_id)),
    PREFS: lambda caller: _stamp_of(ui_prefs_path(caller.user_id)),
    SETTINGS: lambda caller: settings_stamp(*choice_files(caller)),
    PACKAGES: lambda _caller: _packages(),
    LINKS: lambda _caller: _stamp_of(links_path()),
    FOLDERS: _missing,
    BROKEN_OFF: _broken_off,
    PROCESS: lambda caller: state_now(
        get_node(caller.websocket, caller.user),
        caller.websocket.app,
        is_operator(caller.websocket, caller.user),
    ),
}


def _try(read: Callable[[Any], Any], source: str, caller: Any) -> Any:
    try:
        return read(caller)
    except Exception as exc:  # noqa: BLE001 - the lists are read then
        logger.debug("Nothing tells of a list", source=source, error=str(exc))
        return None


def _read_blocking(caller: Any, sources: list[str], look: Look | None) -> dict:
    with one_look(look):
        return {one: _try(_BLOCKING[one], one, caller) for one in sources}


class Marks:
    """The marks of one beat, made together for all the lists that are read."""

    def __init__(
        self,
        caller: Any,
        heard: int,
        wanted: Iterable[str],
        look: Look | None = None,
    ) -> None:
        """``heard`` is another number after all that ``caller``'s page was told.

        ``look`` is the one the lists are read with, so that they see the same files.
        """
        self._caller = caller
        self._heard = heard
        self._wanted = set(wanted)
        self._look = look
        # The moment they were all made: a reading as of then has what they stand for.
        self.made_at = math.inf
        self._made: asyncio.Task[dict[str, Any]] | None = None

    async def of(self, sources: tuple[str, ...]) -> tuple[Any, ...] | None:
        """The marks of ``sources``; None when one of them cannot tell."""
        if not sources:
            return None
        if self._made is None:
            self._made = asyncio.create_task(self._make())
        # Another list may wait for them too when the one that asks is given up.
        made = await asyncio.shield(self._made)
        found = tuple(made[source] for source in sources)
        return None if None in found else found

    async def _make(self) -> dict[str, Any]:
        made: dict[str, Any] = {RUNS: _try(self._runs, RUNS, self._caller)}
        if blocking := sorted(self._wanted & _BLOCKING.keys()):
            made |= await run_in_io_executor(
                _read_blocking, self._caller, blocking, self._look
            )
        self.made_at = moment()
        return made

    def _runs(self, caller: Any) -> Any:
        mark = runs_mark(caller.service(), caller.websocket.app.state.asked)
        return mark and (*mark, self._heard)


def is_empty(content: Any) -> bool:
    """Whether a list has nothing to show, whatever its parts are called."""
    if isinstance(content, dict):
        return all(map(is_empty, content.values()))
    if isinstance(content, (list, tuple)):
        return all(map(is_empty, content))
    return content is None


__all__ = [
    "BROKEN_OFF",
    "FOLDERS",
    "LINKS",
    "PACKAGES",
    "PREFS",
    "PROCESS",
    "PROJECTS",
    "RUNS",
    "SAVED",
    "SETTINGS",
    "Marks",
    "Shown",
    "choice_files",
    "is_empty",
]
