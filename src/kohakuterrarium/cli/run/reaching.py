"""``kt run --at``: the line to the place, before anything starts."""

import asyncio
import sys

from kohakuterrarium.cli.config.prompts import confirm
from kohakuterrarium.cli.run.recipe_terminal import person_at_terminal
from kohakuterrarium.cli.words import say
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.known_host import accept_host, host_key
from kohakuterrarium.hypha.lines.ssh import host_of
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.hypha.pool import reach
from kohakuterrarium.hypha.words import MEETS
from kohakuterrarium.utils.wording.signs import signs_shown


async def reach_or_ask(text: str) -> None:
    """Reach the place ``text``; a person at the terminal is asked once whether a server
    this computer has not met is the right one."""
    try:
        await reach(text)
        return
    except LineError as error:
        place = parse_place(text)
        if error.code != "host_unknown" or not person_at_terminal():
            raise
        if not (key := await host_key(place)):
            raise
        met = signs_shown(f"{say(MEETS, host=host_of(place))}\n\n    {key}\n")
        print(met, file=sys.stderr)
        if not await asyncio.to_thread(confirm, say("It is this server")):
            raise
    await accept_host(place, key)
    await reach(text)


__all__ = ["reach_or_ask"]
