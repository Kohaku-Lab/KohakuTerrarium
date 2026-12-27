"""What ``kt run`` and ``kt resume`` say about the packages before the conversation."""

import asyncio
import sys
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

from kohakuterrarium.builtins.command_words.standing import guard_lines, guards_in
from kohakuterrarium.builtins.prompt_line import prompt_line
from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.packages.installed.newer_words import NEWER_ONES
from kohakuterrarium.terrarium.creature.config_notes import notes_of_team
from kohakuterrarium.utils.console import is_terminal
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.wording.signs import signs_shown

keep_looking = deferred("kohakuterrarium.packages.installed.newer:keep_looking")
notes_to_tell = deferred("kohakuterrarium.core.agent.notes.standing:notes_to_tell")
standing_of = deferred("kohakuterrarium.core.agent.notes.standing:standing_of")
to_tell = deferred("kohakuterrarium.packages.installed.newer:to_tell")
updates_for = deferred("kohakuterrarium.packages.installed.newer:updates_for")


def warn(text: str) -> None:
    prompt_line.leave()
    print(say("Warning: {text}", text=text), file=sys.stderr)


def tell_config_notes(creatures: Iterable[Any]) -> None:
    """What the configs of a team say and KT cannot use, and the updates that may repair it.

    What :func:`tell_guards` tells is left out.
    """
    notes = notes_of_team(creatures, notes_to_tell)
    for note in notes:
        warn(reason(note))
    for name, new in updates_for(notes).items():
        there = say(new.sentence, version=new.version, command=new.command)
        print(f"{name}: {there}", file=sys.stderr)


def tell_guards(creatures: Iterable[Any]) -> None:
    """The guards of a team that cannot check anything, and what helps."""
    for creature in creatures:
        for guard in guards_in(standing_of(creature.agent)):
            warn("\n".join(guard_lines(creature.name, guard, say)))


def tell_places(creatures: Iterable[Any]) -> None:
    """Where the tools of a team work, for each creature that works elsewhere."""
    for creature in creatures:
        if at := creature.agent.place_facts():
            place = signs_shown(f"{at['label']} · {at['folder']}")
            prompt_line.leave()
            told = say("{name} works on {place}", name=creature.name, place=place)
            print(told, file=sys.stderr)


@asynccontextmanager
async def packages_watched(shown: bool = True) -> AsyncIterator[None]:
    """Look for newer packages within the block, and tell a person at the terminal once a
    day which ones an update brings: before it, or after it when that is news."""
    if not shown or not is_terminal(sys.stderr):
        yield
        return
    await _tell_newer()
    looking = asyncio.create_task(keep_looking())
    try:
        yield
    finally:
        looking.cancel()
        await _tell_newer()


async def _tell_newer() -> None:
    if names := await asyncio.to_thread(to_tell):
        prompt_line.leave()
        line = say(NEWER_ONES, names=names, command="kt update --all")
        print(line, file=sys.stderr)


__all__ = ["packages_watched", "tell_config_notes", "tell_guards", "warn"]
