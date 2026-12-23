"""
Review Loop — writer and reviewer iterate until approval.

Demonstrates:
  - ``.until(done, limit=)``: repeat, each result being the next input
  - ``.returns(Model)``: the reviewer's answer as an object, not as text
  - ``>>`` chaining agents with transforms between them
  - ``agent()`` persistent agents: both remember the full conversation,
    so the reviewer sees the evolution and the writer sees all feedback

For a loop with more to it than an end, ``.iterate()`` gives the same rounds to
an ``async for``; see debate_arena.py.

Usage:
    python review_loop.py "Write a haiku about programming"
"""

import asyncio
import sys

from pydantic import BaseModel

from kohakuterrarium.compose import agent
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.errors import NotDoneError

ROUNDS = 5


class Review(BaseModel):
    """What the reviewer answers."""

    approved: bool
    remarks: str


def make_writer_config():
    """Build a persistent tool-free writer that emits only revised text."""
    config = load_agent_config("@kt-biome/creatures/general")
    config.name = "writer"
    config.tools = []
    config.subagents = []
    config.system_prompt = (
        "You are a writer. When given a task or feedback, produce "
        "improved text. Output ONLY the text, no commentary.\n\n"
        "If you receive feedback, revise your work accordingly."
    )
    return config


def make_reviewer_config():
    """Build a persistent reviewer that approves or says what to change."""
    config = load_agent_config("@kt-biome/creatures/general")
    config.name = "reviewer"
    config.tools = []
    config.subagents = []
    config.system_prompt = (
        "You are a strict reviewer. Evaluate the text you receive.\n\n"
        "Say whether you approve it. In the remarks, explain what's wrong and how "
        "to fix it, or give a brief compliment.\n\n"
        "Be demanding — only approve truly good work."
    )
    return config


async def main(task: str) -> None:
    """Iterate writer and reviewer turns until approval or the round limit."""
    print(f"Task: {task}\n")

    async with (
        await agent(make_writer_config(), io="headless") as writer,
        await agent(make_reviewer_config(), io="headless") as reviewer,
    ):

        drafts = []

        def hand_over(text: str) -> str:
            """Keep the draft and make it the reviewer's next task."""
            drafts.append(text)
            print(f"--- Round {len(drafts)} ---\nWriter: {text}\n")
            return f"Review this text:\n\n{text}\n\nIs it good enough?"

        def show(review: Review) -> Review:
            """Print the review on its way back to the writer."""
            print(f"Reviewer: {review.remarks[:200]}\n")
            return review

        write_and_review = writer >> hand_over >> reviewer.returns(Review) >> show

        try:
            await write_and_review.until(lambda r: r.approved, limit=ROUNDS)(task)
            print(f"Approved after {len(drafts)} round(s)!")
        except NotDoneError:
            print(f"Not approved in {ROUNDS} rounds, taking the last version.")
        print(drafts[-1])


if __name__ == "__main__":
    task = " ".join(sys.argv[1:]) or "Write a haiku about programming"
    asyncio.run(main(task))
