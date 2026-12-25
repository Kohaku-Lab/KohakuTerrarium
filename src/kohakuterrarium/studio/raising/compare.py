"""Two generations of one creature, given the same messages side by side.

Both run as sessions of their own. Each has a copy of the folder the trial works in, so
that neither meets what the other writes, and nothing there is changed.
"""

import asyncio
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.ordered import ORDERED
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.incoming.pending import PENDING_ID_KEY, new_pending_id
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.targets import session_path
from kohakuterrarium.studio.manage.unattended import mark_started
from kohakuterrarium.studio.node.sessions.start import start_creature
from kohakuterrarium.studio.raising.generations import Generations
from kohakuterrarium.studio.raising.keeper.ordered import by_trial
from kohakuterrarium.studio.sessions.live.tracking import GENERATION, STUDIO, keep
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

COMPARED = "compared"
# A larger folder is not copied: both work in it itself, and the page says so.
MOST_FILES = 5_000
MOST_BYTES = 200_000_000


@dataclass
class Side:
    """One of the two: its generation, its session file and where it works."""

    generation: str
    path: str
    works_in: Path


@dataclass
class Pair:
    """The comparison of one creature that is open."""

    sides: tuple[Side, Side]
    # The folder of the trial, and whether each has a copy of it.
    works_in: str
    copied: bool
    saying: set[asyncio.Task] = field(default_factory=set)

    def paths(self) -> list[str]:
        return [side.path for side in self.sides]


async def start_pair(
    raising: Any, keys: tuple[str, str], home: Path, source: Path
) -> Pair:
    """Load both generations. ``home`` is where Studio keeps things, ``source`` the
    folder the trial works in."""
    if keys[0] == keys[1]:
        raise InvalidRequestError("Choose two different generations")
    generations = Generations(raising.folder)
    base = raising.own_name()
    places = [home / "trials" / f"{base}-{key}" for key in keys]
    copied = await asyncio.to_thread(_copies, source, places)
    sides: list[Side] = []
    try:
        for key, place in zip(keys, places):
            folder = await asyncio.to_thread(
                generations.copy_to, key, home / COMPARED / f"{base}-{key}"
            )
            works_in = place if copied else source
            sides.append(await _start(raising, key, folder, works_in, copied))
    except BaseException:
        for side in sides:
            await raising.end(side.path)
        raise
    return Pair((sides[0], sides[1]), str(source), copied)


async def _start(
    raising: Any, key: str, folder: Path, works_in: Path, copied: bool
) -> Side:
    config = await asyncio.to_thread(load_agent_config, folder)
    # It is compared by what it answers, not by when it wakes.
    config.triggers = []
    session = await start_creature(
        raising.service,
        config=config,
        pwd=str(works_in),
        watched=True,
        comes_back=False,
    )
    store = raising.engine._session_stores[session.session_id]
    about = {GENERATION: key}
    await mark_started(store, STUDIO, str(raising.folder), COMPARED, about=about)
    path = session_path(raising.service, session.session_id)
    await asyncio.to_thread(keep, path, raising.mark())
    creature = raising.live(path)
    own = {one.name for one in config.tools if one.type == "custom"}
    given = works_in if copied else None
    environment = raising.engine._environments[creature.graph_id]
    environment.register(ORDERED, by_trial(lambda: given, lambda: own))
    creature.agent.output_router.look_nearby(lambda: True)
    return Side(key, path, works_in)


def say_to_both(raising: Any, pair: Pair, messages: list[str]) -> None:
    """Give both the messages, each the next one as soon as it has answered."""
    for side in pair.sides:
        if (creature := raising.live(side.path)) is None:
            raise InvalidRequestError("The comparison has ended")
        task = asyncio.create_task(_say(creature, messages))
        pair.saying.add(task)
        task.add_done_callback(pair.saying.discard)


async def _say(creature: Any, messages: list[str]) -> None:
    for text in messages:
        event = create_user_input_event(text, source="studio")
        event.context[PENDING_ID_KEY] = new_pending_id()
        try:
            await creature.inject_event(event)
        except Exception as exc:  # noqa: BLE001 - its conversation shows what failed
            logger.warning("A compared creature did not answer", error=str(exc))
            return


async def end_pair(raising: Any, pair: Pair) -> None:
    """End both conversations; History keeps them."""
    for task in list(pair.saying):
        task.cancel()
    for side in pair.sides:
        await raising.end(side.path)


def _copies(source: Path, places: list[Path]) -> bool:
    """Make ``places`` copies of ``source``; False when it is too large for that."""
    count = size = 0
    if any(place.is_relative_to(source) for place in places):
        return False
    for folder, _, names in os.walk(source):
        count += len(names)
        size += sum(os.lstat(os.path.join(folder, name)).st_size for name in names)
        if count > MOST_FILES or size > MOST_BYTES:
            return False
    for place in places:
        shutil.rmtree(place, ignore_errors=True)
        if not source.is_dir():
            place.mkdir(parents=True, exist_ok=True)
            continue
        try:
            shutil.copytree(source, place, symlinks=True, dirs_exist_ok=True)
        except OSError as exc:
            logger.warning("The folder of a trial is not copied", error=str(exc))
            return False
    return True


__all__ = ["Pair", "Side", "end_pair", "say_to_both", "start_pair"]
