"""ktui in the terminal it is started in, with a creature whose answers are written here."""

import asyncio
import sys
from pathlib import Path

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.terminal.ktui import KtuiConfig, KtuiShell
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

ANSWER = "**琥珀** hears you. 你好! A list:\n\n- one\n- two\n\n`code` ends it."


async def main(folder: Path) -> None:
    async with Terrarium(pwd=str(folder)) as engine:
        config = AgentConfig(
            name="kohaku",
            system_prompt="You answer.",
            agent_path=folder,
            input=InputConfig(type="none"),
            output=OutputConfig(type="stdout"),
        )
        answers = [ScriptEntry(ANSWER, delay_per_chunk=0.02) for _ in range(5)]
        creature = await engine.add_creature(
            config, llm=ScriptedLLM(answers), session=str(folder / "trial.kohakutr")
        )
        shell = KtuiShell(
            engine, creature.creature_id, KtuiConfig(renderer="fullscreen")
        )
        shell.attach(creature)
        await shell.run()
    (folder / "ktui-ended").write_text("by itself")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
