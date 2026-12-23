"""
Pipeline Transforms — chaining agents with data transformations.

Demonstrates the power of ``>>`` auto-wrapping:
  - Plain functions are automatically lifted into the pipeline
  - ``str.strip``, lambdas, async functions — all work in ``>>``
  - ``.returns(type)`` reads an answer as data; a wrong form is asked for again
  - ``.each(limit=)`` runs a step for every item of a list
  - Mix agents and pure functions freely

This example builds a data extraction pipeline:
  1. Agent reads a document and returns the people in it as a list
  2. Agent describes the role of each of them, a few at a time
  3. Pure function puts both together
  4. Pure function formats the final report

Usage:
    python pipeline_transforms.py
"""

import asyncio

from pydantic import BaseModel

from kohakuterrarium.compose import factory, pure
from kohakuterrarium.core.config.load import load_agent_config


class Person(BaseModel):
    """Somebody the document mentions."""

    name: str
    role: str
    description: str = ""


def make_extractor_config():
    """Build a tool-free agent configuration that finds people and their roles."""
    config = load_agent_config("@kt-biome/creatures/general")
    config.name = "extractor"
    config.tools = []
    config.subagents = []
    config.system_prompt = (
        "You are a data extractor. Given text, extract all mentioned people "
        "and their roles. Leave their descriptions empty."
    )
    return config


def make_enricher_config():
    """Build a tool-free agent configuration that describes one role."""
    config = load_agent_config("@kt-biome/creatures/general")
    config.name = "enricher"
    config.tools = []
    config.subagents = []
    config.system_prompt = (
        "You are a data enricher. Given a person's name and role, "
        "provide a one-sentence description of what that role typically involves. "
        "Output ONLY the description, no commentary."
    )
    return config


def format_report(people: list[Person]) -> str:
    """Format enriched person records as a Markdown report."""
    lines = ["# Extracted People\n"]
    for person in people:
        lines.append(f"**{person.name}** — {person.role}")
        if person.description:
            lines.append(f"  {person.description}")
        lines.append("")
    return "\n".join(lines)


async def main() -> None:
    """Extract, enrich, and format people mentioned in a sample document."""
    document = (
        "The project is led by Alice Chen, the CTO, who oversees the technical "
        "direction. Bob Martinez serves as the lead architect, responsible for "
        "system design. Carol Wright is the product manager who coordinates "
        "between engineering and stakeholders. Dave Kim handles DevOps and "
        "infrastructure as the site reliability engineer."
    )

    print(f"Document:\n{document}\n")

    extractor = factory(make_extractor_config(), io="headless")
    enricher = factory(make_enricher_config(), io="headless")

    async def describe(person: Person) -> Person:
        """Ask about one person and return the completed record."""
        role = await enricher(f"{person.name}, {person.role}")
        return person.model_copy(update={"description": role})

    # ``>>`` lifts the plain functions into the pipeline.
    find = extractor.returns(list[Person])
    pipeline = find >> pure(describe).each(limit=4) >> format_report

    # The record has every step with its answer, time and tokens.
    trace = await pipeline.trace(document)
    print(trace.value)
    print(trace)


if __name__ == "__main__":
    asyncio.run(main())
