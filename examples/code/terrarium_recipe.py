"""
Run a terrarium recipe from Python.

``Terrarium.from_recipe`` adds every creature of the recipe to one graph and
makes its channels and wires. The program puts a task on a channel, prints
who starts and ends a turn and what is said on the channels, and stops when
the team has written to ``results``.

Usage:
    python terrarium_recipe.py "Fix the off-by-one error in src/pagination.py"
"""

import asyncio
import sys

from kohakuterrarium import EventFilter, EventKind, Terrarium
from kohakuterrarium.core.channel import ChannelMessage

TASK = "Fix the off-by-one error in src/pagination.py"
LONGEST_SECONDS = 600


async def watch(engine: Terrarium) -> None:
    """Print turns and channel messages until ``results`` gets one."""
    kinds = {EventKind.CREATURE_TURN, EventKind.CHANNEL_MESSAGE}
    async for event in engine.subscribe(EventFilter(kinds=kinds)):
        if event.kind is EventKind.CREATURE_TURN:
            state = "works" if event.payload["is_processing"] else "is done"
            print(f"  {event.creature_id} {state}")
            continue
        message = event.payload
        print(f"  #{event.channel} {message['sender']}: {message['content']}")
        if event.channel == "results":
            return


async def main(task: str) -> None:
    """Load the recipe, give it the task and wait for the result."""
    recipe = "@kt-biome/terrariums/swe_team"
    engine = await Terrarium.from_recipe(recipe, io="headless")
    async with engine:
        graph_id = engine.list_graphs()[0].graph_id
        print(f"{len(engine)} creatures in {graph_id}")

        watcher = asyncio.create_task(watch(engine))
        await asyncio.sleep(0)  # the subscription begins before the task is sent
        tasks = engine.channel(graph_id, "tasks")
        await tasks.send(ChannelMessage(sender="user", content=task))
        try:
            await asyncio.wait_for(watcher, LONGEST_SECONDS)
        except asyncio.TimeoutError:
            print(f"No result after {LONGEST_SECONDS} seconds.")


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or TASK))
