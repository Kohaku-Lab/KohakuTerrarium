"""Fit the system prompt and the tool list into the context of a small model.

A model with a large context gets everything its creature is configured with. For a
small one :func:`fitted_sections` leaves out, in this order and only as far as needed:
the documentation of tools inside the prompt, the part about presenting an answer, and
tools. Those are named in one line of the prompt, and ``info`` brings them back.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.core.tools.gate import (
    visible_catalog,
    visible_subagent_names,
    visible_tool_names,
)
from kohakuterrarium.core.tools.schemas import build_tool_schemas
from kohakuterrarium.llm.room import Room
from kohakuterrarium.modules.tool.doc_mode import DOC_MODE_FULL, DOC_MODE_STANDARD
from kohakuterrarium.prompt.sections import Section
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

INFO, MEMORY = "info", "memory"
# What a creature can do least without, whatever its configuration names first.
_FIRST = (INFO, "read")
# The memory of a creature comes before its other tools when it leaves most of the room.
_MEMORY_SHARE = 4
# The parts of a prompt that are about one tool, whose name follows.
_OF_A_TOOL = ("guidance:", "function:", "doc:")
# Of a token budget, the bytes of the index of skills: a sixteenth of the context.
_SKILL_SHARE, _BYTES_PER_TOKEN = 16, 4


@dataclass(frozen=True)
class PromptFit:
    """What of a creature's configuration its prompt holds."""

    doc_mode: str
    skill_bytes: int
    presentation: bool = True


Compose = Callable[[PromptFit], list[Section]]


def fitted_sections(agent: Any, room: Room, compose: Compose) -> list[Section]:
    """The parts of the prompt of ``agent`` for ``room``; puts tools aside as needed."""
    config, registry = agent.config, agent.registry
    fit = PromptFit(config.tool_doc_mode, config.skill_index_budget_bytes)
    registry.put_aside(())
    if not room.small:
        return compose(fit)
    share = room.tokens // _SKILL_SHARE * _BYTES_PER_TOKEN
    fit = replace(fit, skill_bytes=min(fit.skill_bytes, share))
    plain = replace(fit, presentation=False)
    if fit.doc_mode == DOC_MODE_FULL:
        plain = replace(plain, doc_mode=DOC_MODE_STANDARD)
    beside = _tokens(agent.added_sections()) if hasattr(agent, "added_sections") else 0
    schemas = _schema_tokens(agent)
    for one in dict.fromkeys((fit, replace(plain, presentation=True), plain)):
        sections = compose(one)
        if _tokens(sections) + beside + sum(schemas.values()) <= room.opening:
            return sections
    return _with_fewer_tools(agent, room, compose, plain, beside, schemas)


def _with_fewer_tools(
    agent: Any,
    room: Room,
    compose: Compose,
    fit: PromptFit,
    beside: int,
    schemas: dict[str, int],
) -> list[Section]:
    registry = agent.registry
    if registry.get_tool(INFO) is None:
        agent._ensure_info_tool()
        schemas = _schema_tokens(agent)
    own, families = _in_order(agent, schemas)
    registry.put_aside(name for family in families for name in family)
    sections = compose(fit)
    costs = dict(schemas)
    fixed = beside
    for section in sections:
        name = _tool_of(section)
        if name in costs:
            costs[name] += _tokens([section])
        else:
            fixed += _tokens([section])
    left = max(room.opening - fixed, room.tools)
    if costs.get(MEMORY, left) <= left // _MEMORY_SHARE:
        families = [[one for one in family if one != MEMORY] for family in families]
        own = [MEMORY, *(one for one in own if one != MEMORY)]
    kept: set[str] = set()
    for name in own:
        if costs[name] <= left or registry.was_asked_for(name):
            kept.add(name)
            left -= costs[name]
    more: list[str] = []
    for family in families:
        for name in family:
            if costs[name] > left:
                break
            more.append(name)
            left -= costs[name]
    while True:
        named = kept.union(more)
        registry.put_aside(name for name in costs if name not in named)
        sections = compose(fit)
        size = _tokens(sections) + beside + sum(schemas[name] for name in named)
        if size <= room.opening or not more:
            break
        more.pop()
    logger.info(
        "Tools put aside for a small context",
        agent_name=agent.config.name,
        room=room.tokens,
        tools=len(named),
        aside=len(costs) - len(named),
    )
    return sections


def _in_order(agent: Any, names: Iterable[str]) -> tuple[list[str], list[list[str]]]:
    """The names of tools with the most needed ones first, and those KT adds in groups.

    First come the ones that the model asked for, ``info``, ``read``, the tools of the
    creature in the order of its configuration, and its sub-agents.
    """
    registry = agent.registry
    configured = [str(getattr(one, "name", one)) for one in agent.config.tools]
    places = {registry.current_name(name): at for at, name in enumerate(configured)}
    subagents = registry.list_subagents()
    own, families = [], {}
    for name in names:
        if registry.was_asked_for(name) or name in _FIRST:
            own.append((0, name))
        elif name in places:
            own.append((1 + places[name], name))
        elif name in subagents:
            own.append((1 + len(places), name))
        else:
            families.setdefault(name.partition("_")[0], []).append(name)
    own.sort(key=lambda one: one[0])
    return [name for _, name in own], list(families.values())


def _schema_tokens(agent: Any) -> dict[str, int]:
    """The visible tools and sub-agents with what the schema of each takes."""
    config, registry = agent.config, agent.registry
    visibility = visible_catalog(
        registry, getattr(agent, "plugins", None), getattr(agent, "output_router", None)
    )
    names = [
        *visible_tool_names(registry, visibility),
        *visible_subagent_names(registry, visibility),
    ]
    sizes = dict.fromkeys(names, 0)
    if config.tool_format != "native":
        return sizes
    for schema in build_tool_schemas(
        registry,
        tool_doc_mode=config.tool_doc_mode,
        background_jobs=config.background_jobs,
    ):
        if schema.name in sizes:
            sizes[schema.name] = int(closer_tokens(json.dumps(schema.to_api_format())))
    return sizes


def _tool_of(section: Section) -> str:
    begins = next((one for one in _OF_A_TOOL if section.key.startswith(one)), None)
    return section.key.removeprefix(begins) if begins else ""


def _tokens(sections: Iterable[Section]) -> int:
    return int(sum(closer_tokens(one.group + one.text) for one in sections))


__all__ = ["PromptFit", "fitted_sections"]
