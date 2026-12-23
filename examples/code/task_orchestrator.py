"""
Task Orchestrator — decompose tasks, dispatch to specialist agents.

Uses the composition algebra:
  - ``factory()`` for ephemeral specialists (created and destroyed per task)
  - ``.returns(list[Task])`` to read the plan as data
  - ``.each(limit=)`` to run the tasks of one wave at the same time

Why code, not a terrarium recipe?
  - Specialist count and role are derived from the plan at runtime.
  - Dependency ordering requires a DAG executor rather than broadcast channels.
  - Each specialist exists for only one sub-task.

Example:
    python task_orchestrator.py "Build a landing page for a coffee shop"
"""

import asyncio
import sys
from typing import Literal

from pydantic import BaseModel

from kohakuterrarium.compose import factory, pure
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.types import ToolConfigItem


class Task(BaseModel):
    """One sub-task of the plan."""

    id: str
    description: str
    specialist: Literal["writer", "designer", "coder", "reviewer"] = "writer"
    depends_on: list[str] = []


SPECIALIST_PROMPTS = {
    "planner": (
        "You are a project planner. Given a task, break it into 3-6 sub-tasks "
        "with the ids t1, t2 and so on, and name what each depends on."
    ),
    "writer": (
        "You are a copywriter. Write clear, compelling copy for the task described. "
        "Output the final text directly, no commentary."
    ),
    "designer": (
        "You are a UI/UX designer. Describe the visual design: layout, colors, "
        "typography, components. Be specific enough that a developer can implement it."
    ),
    "coder": (
        "You are a frontend developer. Write clean HTML/CSS/JS code. "
        "Output only the code, no explanation."
    ),
    "reviewer": (
        "You are a quality reviewer. Review the work done so far and provide "
        "specific, actionable feedback. Note what's good and what needs improvement."
    ),
}


def make_specialist_config(role: str, context: str = ""):
    """Build an ephemeral specialist with dependency context and minimal tools."""
    config = load_agent_config("@kt-biome/creatures/general")
    config.name = f"specialist-{role}"
    config.tools = (
        []
        if role != "coder"
        else [
            ToolConfigItem(name="write"),
            ToolConfigItem(name="read"),
        ]
    )
    config.subagents = []
    prompt = SPECIALIST_PROMPTS.get(role, f"You are a {role}.")
    if context:
        prompt += f"\n\nContext from previous tasks:\n{context}"
    config.system_prompt = prompt
    return config


def topological_waves(tasks: list[Task]) -> list[list[Task]]:
    """Group tasks into dependency-safe waves or reject a deadlocked plan."""
    done: set[str] = set()
    remaining = list(tasks)
    waves: list[list[Task]] = []

    while remaining:
        wave = [t for t in remaining if all(d in done for d in t.depends_on)]
        if not wave:
            raise RuntimeError(f"Deadlock: {[t.id for t in remaining]} can't proceed")
        waves.append(wave)
        done.update(t.id for t in wave)
        remaining = [t for t in remaining if t.id not in done]

    return waves


async def orchestrate(request: str) -> None:
    """Plan a request, execute its dependency waves, and print results."""
    print(f'\n{"=" * 60}')
    print(f"REQUEST: {request}")
    print(f'{"=" * 60}')

    # The planner is ephemeral; a plan of the wrong form is asked for again.
    print("\n[1/3] Planning...")
    planner = factory(make_specialist_config("planner"), io="headless")
    plan = await planner.returns(list[Task])(request)

    print(f"\nPlan: {len(plan)} sub-tasks")
    for task in plan:
        deps = f" (after {task.depends_on})" if task.depends_on else ""
        print(f"  {task.id}: [{task.specialist}] {task.description}{deps}")

    print("\n[2/3] Executing...")
    results: dict[str, str] = {}

    async def work_on(task: Task) -> None:
        """Give one task to a fresh specialist that knows what it builds on."""
        context = "\n".join(
            f"--- {dep} ---\n{results[dep]}"
            for dep in task.depends_on
            if dep in results
        )
        config = make_specialist_config(task.specialist, context)
        results[task.id] = await factory(config, io="headless")(task.description)
        preview = results[task.id][:100].replace("\n", " ")
        print(f"  [{task.id}] Done: {preview}...")

    # Tasks in one wave have no unresolved dependencies and can run concurrently.
    for wave in topological_waves(plan):
        print(f"\n  Wave: {[task.id for task in wave]}")
        await pure(work_on).each(limit=4)(wave)

    print(f'\n[3/3] Results\n{"=" * 60}')
    for task in plan:
        print(f"\n--- {task.id}: {task.description} ---")
        text = results[task.id]
        print(text[:500])
        if len(text) > 500:
            print(f"... ({len(text)} chars total)")

    print(f'\n{"=" * 60}')
    print(f"Completed {len(plan)} sub-tasks for: {request}")


if __name__ == "__main__":
    request = " ".join(sys.argv[1:]) or "Build a landing page for a coffee shop"
    asyncio.run(orchestrate(request))
