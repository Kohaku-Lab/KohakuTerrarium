"""Run the novel writer terrarium on the engine and seed it with a story prompt.

Usage:
    python run.py "A story about a lighthouse keeper"

The chapters land in ``example_output/novel_terrarium`` below the current folder.
The program stops when the writer announces the finished book on ``draft``.
"""

import asyncio
import sys
from pathlib import Path

from kohakuterrarium import EventFilter, EventKind, Terrarium
from kohakuterrarium.core.channel import ChannelMessage

DEFAULT_SEED = "A story about a lighthouse keeper"
LONGEST_SECONDS = 1800


async def watch(engine: Terrarium) -> None:
    """Print what the team does until the writer has finished the book."""
    kinds = {EventKind.CREATURE_TURN, EventKind.CHANNEL_MESSAGE}
    async for event in engine.subscribe(EventFilter(kinds=kinds)):
        if event.kind is EventKind.CHANNEL_MESSAGE:
            message = event.payload
            print(f"#{event.channel} {message['sender']}: {message['content']}")
            if event.channel == "draft":
                return
        elif event.payload["is_processing"]:
            print(f"{event.creature_id} works")


async def main() -> None:
    """Load the recipe, send the seed on its channel, and let the creatures work."""
    seed = " ".join(sys.argv[1:]) or DEFAULT_SEED
    output_dir = Path.cwd() / "example_output" / "novel_terrarium"
    output_dir.mkdir(parents=True, exist_ok=True)

    engine = await Terrarium.from_recipe(
        str(Path(__file__).parent), pwd=str(output_dir), io="headless"
    )
    async with engine:
        graph_id = next(iter(engine.list_graphs())).graph_id
        print(f"Creatures: {[c.name for c in engine.list_creatures()]}")
        print(f"Output dir: {output_dir}")
        watcher = asyncio.create_task(watch(engine))
        await asyncio.sleep(0)  # the subscription begins before the seed is sent
        await engine.channel(graph_id, "seed").send(
            ChannelMessage(sender="user", content=seed)
        )
        try:
            await asyncio.wait_for(watcher, LONGEST_SECONDS)
        except asyncio.TimeoutError:
            print(f"Not finished after {LONGEST_SECONDS} seconds.")


if __name__ == "__main__":
    asyncio.run(main())
