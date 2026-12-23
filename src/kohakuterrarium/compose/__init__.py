"""Agent Composition Algebra — Pythonic operators for combining agents.

Usage::

    from kohakuterrarium.compose import agent, factory, first, step

    # A creature made for each question; the answer read as a type.
    finder = factory("@kt-biome/creatures/general", io="headless")
    find = finder.returns(list[str])

    # Sequence, parallel work, fallback, retries, and every item of a list.
    audit = find >> checker.within(300).each(limit=8) >> writer
    safe = (audit * 2) | generalist

    # Repeat until it is good enough.
    label = (writer >> reviewer).until(lambda text: "APPROVED" in text, limit=5)

    # Creatures that already live in a terrarium.
    draft = step(engine["writer"]) >> step(engine["reviewer"])

    # The result with the record of every step, or both as they happen.
    trace = await safe.trace(task)
    async for event in safe.stream(task): ...
"""

from kohakuterrarium.compose.agent import (
    AgentFactory,
    AgentRunnable,
    CreatureStep,
    ResidentStep,
    agent,
    factory,
    step,
)
from kohakuterrarium.compose.core import (
    BaseRunnable,
    Each,
    FailsWhen,
    Fallback,
    First,
    PipelineIterator,
    Product,
    Pure,
    Retry,
    Router,
    Runnable,
    Sequence,
    Until,
    Within,
    first,
    pure,
)
from kohakuterrarium.compose.record import FlowEnded, StepEvent, StepRecord, Trace

__all__ = [
    "AgentFactory",
    "AgentRunnable",
    "BaseRunnable",
    "CreatureStep",
    "Each",
    "FailsWhen",
    "Fallback",
    "First",
    "FlowEnded",
    "PipelineIterator",
    "Product",
    "Pure",
    "ResidentStep",
    "Retry",
    "Router",
    "Runnable",
    "Sequence",
    "StepEvent",
    "StepRecord",
    "Trace",
    "Until",
    "Within",
    "agent",
    "factory",
    "first",
    "pure",
    "step",
]
