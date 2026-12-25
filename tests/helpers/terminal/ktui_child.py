"""ktui in a process of its own that a test can kill: ``python -m tests.helpers.terminal.ktui_child <folder>``.

It asks for a long story, types a second message while the story is written, and
says ``typed`` on standard output once the story went on after that.
"""

import asyncio
import re
import sys
from pathlib import Path

from kohakutui import App

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terminal.ktui import KtuiConfig, KtuiShell
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.waiting import wait_until

STORY = "".join(f"Part {number}.\n\n" for number in range(5000))


async def main(folder: Path) -> None:
    # ktui takes what is printed while it runs.
    out = sys.stdout
    app = App(backend="test", size=(100, 30), interrupt="event")
    async with Terrarium(pwd=str(folder)) as engine:
        config = AgentConfig(
            name="alone",
            system_prompt="You are alone.",
            agent_path=folder,
            input=InputConfig(type="none"),
            output=OutputConfig(type="stdout"),
        )
        creature = await engine.add_creature(
            config,
            llm=ScriptedLLM([ScriptEntry(STORY, delay_per_chunk=0.05)]),
            session=str(folder / "alone.kohakutr"),
        )
        settings = KtuiConfig(renderer="fullscreen")
        shell = KtuiShell(engine, creature.creature_id, settings, app=app)
        shell.attach(creature)
        running = asyncio.create_task(shell.run())

        def screen() -> str:
            return "\n".join(app.screen())

        async def send(text: str) -> None:
            app.inject({"text": text}, {"key": "enter"})

        def part() -> int:
            """The newest part of the story on the screen."""
            return max(map(int, re.findall(r"Part (\d+)\.", screen())), default=0)

        await wait_until(lambda: shell.composer is not None)
        await send("Tell me a story")
        await wait_until(lambda: part() > 1, what="the story")
        await send("And the pears?")
        await wait_until(lambda: "queued" in screen(), what="the queued message")
        seen = part()
        await wait_until(lambda: part() > seen + 3, what="more of the story")
        print("typed", file=out, flush=True)
        await running


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
