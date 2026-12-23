"""
Terrarium Flow — creatures of a terrarium take turns in an order you decide.

Demonstrates:
  - ``step(creature)``: a creature that already lives in a terrarium as a step
  - ``.until(done, limit=)``: rounds until the reviewer agrees
  - ``.stream(x)``: what the creatures write, while they write it

The creatures keep their conversations and share one session file, so the work
can be opened again later in the web page, in ktui or with ``kt resume``.
Channels are for creatures that decide by themselves when to speak; a flow is
for an order that is the same every time.

Usage:
    python terrarium_flow.py "Write a label for a fern"
"""

import asyncio
import sys

from kohakuterrarium import Terrarium, TextChunk
from kohakuterrarium.compose import FlowEnded, StepEvent, step
from kohakuterrarium.core.config.load import load_agent_config


def make_config(name: str, prompt: str):
    """Build a tool-free creature with one task."""
    config = load_agent_config("@kt-biome/creatures/general")
    config.name = name
    config.tools = []
    config.subagents = []
    config.system_prompt = prompt
    return config


async def main(task: str) -> None:
    """Let a writer and a reviewer of one terrarium work until both are content."""
    async with Terrarium(session_dir="sessions") as engine:
        writer = await engine.add_creature(
            make_config("writer", "You write short texts. Answer with the text only."),
            io="headless",
        )
        reviewer = await engine.add_creature(
            make_config(
                "reviewer",
                "You review short texts. Say what to change, or repeat the text "
                "with APPROVED in front of it when it is good.",
            ),
            graph=writer.graph_id,
            io="headless",
        )

        flow = (step(writer) >> step(reviewer)).until(
            lambda answer: answer.startswith("APPROVED"), limit=5
        )

        speaking = None
        async for event in flow.stream(task):
            match event:
                case StepEvent(at, TextChunk(text)):
                    if at is not speaking:
                        speaking = at
                        print(f"\n\n{at.name}: ", end="")
                    print(text, end="", flush=True)
                case FlowEnded(trace):
                    print(f"\n\n{trace}")


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "Write a label for a fern"))
