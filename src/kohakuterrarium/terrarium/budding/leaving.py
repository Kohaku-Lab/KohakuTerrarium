"""What becomes of the copy of a project when the creature that worked in it leaves."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.budding.copies import (
    PLACE,
    is_inside,
    root_in,
    worked_in,
)
from kohakuterrarium.terrarium.budding.folder import OwnFolder, birth_of, tidy
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

# Git looks at so many copies at a time.
_AT_ONCE = 4
# Who removes a creature waits this long to hear what stays of its copy.
_WAIT_S = 20.0
_MOST_TOLD = 200


def buds_place(engine: "Terrarium") -> Path:
    """Where the copies of projects are that buds work in, by the name that the working
    folder of a creature has."""
    return real_path(Path(engine.data_dir or config_dir()) / PLACE)


def session_folders(engine: "Terrarium") -> list[Path]:
    """The folders in which the sessions of ``engine`` are saved."""
    named = (engine._session_dir, engine._split_dir)
    beside = (Path(one.path).parent for one in engine._session_stores.values())
    return list(dict.fromkeys([*(Path(one) for one in named if one), *beside]))


@dataclass(frozen=True)
class Leaving:
    """A creature that worked in the copy ``root``; ``said`` is what its session says of it."""

    creature: "Creature"
    root: Path
    said: OwnFolder | None


class CopiesOfBuds:
    """Tidies the copies whose creatures leave an engine, and knows which of them stay."""

    def __init__(self, engine: "Terrarium") -> None:
        self._engine = engine
        self._turn = asyncio.Semaphore(_AT_ONCE)
        self._tasks: set[asyncio.Task] = set()
        self._left: dict[str, dict[str, str]] = {}

    def of(self, creature: "Creature") -> Leaving | None:
        """The copy that ``creature`` works in; None when it works in none."""
        agent, descent = creature.agent, creature.descent
        folder = getattr(getattr(agent, "executor", None), "_working_dir", None)
        root = root_in(buds_place(self._engine), folder) if folder else None
        said = None
        if descent is not None and descent.own is not None:
            store = self._engine._session_stores.get(creature.graph_id)
            session = store.meta.get("session_id") if store is not None else ""
            # A copy of a session says the same of the bud that it was copied from.
            if descent.session == str(session or ""):
                said = descent.own
                root = root or root_in(buds_place(self._engine), said.root)
        return None if root is None else Leaving(creature, root, said)

    def leave(self, leaving: Leaving) -> asyncio.Task[None]:
        """Tidy the copy of a creature that was removed."""
        task = asyncio.get_running_loop().create_task(self._leave(leaving))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _leave(self, leaving: Leaving) -> None:
        own, is_used = await self.tidy(leaving)
        if own is None or is_used:
            return
        creature = leaving.creature
        logger.info(
            "The copy of a bud stays",
            bud=creature.name,
            folder=own.root,
            branch=own.branch,
        )
        row = {"name": creature.name, "folder": own.root, "branch": own.branch}
        self._left[creature.creature_id] = row
        while len(self._left) > _MOST_TOLD:
            del self._left[next(iter(self._left))]

    async def tidy(self, leaving: Leaving) -> tuple[OwnFolder | None, bool]:
        """Tidy the copy; returns it when it is still there, and whether others use it."""
        async with self._turn:
            engine, creature = self._engine, leaving.creature
            is_used = any(
                one is not creature and _works_in(one, leaving.root)
                for one in engine._creatures.values()
            ) or any(
                one.creature_id == creature.creature_id
                for one in engine.left_running.running()
            )
            own_sessions = {one.kept_path for one in engine._session_stores.values()}
            folders = session_folders(engine)
            return await asyncio.to_thread(
                _tidy, leaving, folders, own_sessions, is_used
            )

    async def settle(self, tasks: Iterable[asyncio.Task[None]]) -> None:
        """Wait for these, but not for long; the rest goes on."""
        if tasks := list(tasks):
            await asyncio.wait(tasks, timeout=_WAIT_S)

    def left_by(self, creature_ids: Iterable[str]) -> list[dict[str, str]]:
        """``name``, ``folder`` and ``branch`` of the copies that stay of removed creatures."""
        return [self._left[one] for one in creature_ids if one in self._left]


def _works_in(creature: Any, root: Path) -> bool:
    folder = getattr(getattr(creature.agent, "executor", None), "_working_dir", None)
    return folder is not None and is_inside(folder, root)


def _tidy(
    leaving: Leaving, folders: list[Path], own_sessions: set[str], is_used: bool
) -> tuple[OwnFolder | None, bool]:
    root = leaving.root
    if not root.exists():
        return None, False
    born = birth_of(root)
    own = born[0] if born else leaving.said
    if own is None:
        return None, False
    if born and born[1]:
        folders = [*folders, Path(born[1]).parent]
    # Who works in the sessions of this engine is known by its creatures.
    used = worked_in(folders, without=own_sessions)
    if is_used or any(is_inside(one, root) for one in used):
        return own, True
    return (None if tidy(own, wait=False) else own), False


__all__ = ["CopiesOfBuds", "Leaving", "buds_place", "session_folders"]
