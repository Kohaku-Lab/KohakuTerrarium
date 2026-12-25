"""How many tokens each part of what a model reads with every request takes."""

import json
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import (
    visible_catalog,
    visible_subagent_names,
    visible_tool_names,
)
from kohakuterrarium.core.tools.schemas import build_tool_schemas
from kohakuterrarium.modules.tool.doc_mode import DEFAULT_DOC_MODE
from kohakuterrarium.prompt.sections import BASE, PLUGIN, WHOLE, Section
from kohakuterrarium.prompt.tool_contributions import tool_guidance_sections

# Begins the key of what is pinned to the front of a conversation.
PIN_SECTION = "pin:"
# The parts of a prompt that are about one tool, whose name follows.
_OF_A_TOOL = ("guidance:", "function:", "doc:")
SKILLS = "skills"


def tokens_of(sections: Iterable[Section]) -> int:
    return int(sum(closer_tokens(one.group + one.text) for one in sections))


def tool_of(section: Section) -> str:
    """The tool or sub-agent that a part of a prompt is about, else ""."""
    begins = next((one for one in _OF_A_TOOL if section.key.startswith(one)), None)
    return section.key.removeprefix(begins) if begins else ""


def schema_tokens(
    registry: Registry,
    *,
    tool_doc_mode: str = DEFAULT_DOC_MODE,
    background_jobs: bool = True,
) -> dict[str, int]:
    """What the schema of each tool and sub-agent in ``registry`` takes."""
    schemas = build_tool_schemas(
        registry, tool_doc_mode=tool_doc_mode, background_jobs=background_jobs
    )
    return {
        one.name: int(closer_tokens(json.dumps(one.to_api_format()))) for one in schemas
    }


def offered_tokens(registry: Registry) -> dict[str, int]:
    """What each tool and sub-agent in ``registry`` adds to a creature at most.

    A description that names tools the creature lacks is shorter there.
    """
    sizes = schema_tokens(registry)
    for one in tool_guidance_sections(registry, registry.list_tools()):
        sizes[tool_of(one)] = sizes.get(tool_of(one), 0) + tokens_of([one])
    return sizes


def visible_schema_tokens(agent: Any) -> dict[str, int]:
    """The visible tools and sub-agents of ``agent`` with what the schema of each takes."""
    config, registry = agent.config, agent.registry
    visibility = visible_catalog(
        registry, getattr(agent, "plugins", None), getattr(agent, "output_router", None)
    )
    names = [
        *visible_tool_names(registry, visibility),
        *visible_subagent_names(registry, visibility),
    ]
    if config.tool_format != "native":
        return dict.fromkeys(names, 0)
    sizes = schema_tokens(
        registry,
        tool_doc_mode=config.tool_doc_mode,
        background_jobs=config.background_jobs,
    )
    return {name: sizes.get(name, 0) for name in names}


def read_each_time(agent: Any) -> list[dict[str, Any]]:
    """The parts that every request of ``agent`` carries beside its conversation.

    ``{kind, name, tokens, origin}``: ``kind`` is prompt, tool, subagent, plugin,
    skills, pinned or framework; one of the framework is named by its key. ``origin``
    says who brings a tool or a sub-agent.
    What a plugin adds to single requests is in none of them.
    """
    registry = agent.registry
    subagents = set(registry.list_subagents())
    sizes: dict[tuple[str, str], int] = {}

    def add(kind: str, name: str, tokens: int) -> None:
        sizes[kind, name] = sizes.get((kind, name), 0) + tokens

    for section in agent.prompt_parts():
        add(*_about(section, subagents), tokens_of([section]))
    for name, tokens in visible_schema_tokens(agent).items():
        add("subagent" if name in subagents else "tool", name, tokens)
    return [
        {
            "kind": kind,
            "name": name,
            "tokens": tokens,
            "origin": _origin(registry, kind, name),
        }
        for (kind, name), tokens in sizes.items()
    ]


def _about(section: Section, subagents: set[str]) -> tuple[str, str]:
    """The kind and the name of what a part of a prompt is about."""
    if name := tool_of(section):
        return ("subagent" if name in subagents else "tool"), name
    for begins, kind in ((PLUGIN, "plugin"), (PIN_SECTION, "pinned")):
        if section.key.startswith(begins):
            return kind, section.key.removeprefix(begins)
    if section.key in (BASE, WHOLE):
        return "prompt", ""
    if section.key == SKILLS:
        return "skills", ""
    return "framework", section.key


def _origin(registry: Registry, kind: str, name: str) -> dict[str, str] | None:
    origin = None
    if kind == "tool":
        origin = registry.get_origin(name)
    elif kind == "subagent":
        origin = registry.get_subagent_origin(name)
    return {"kind": origin.kind, "name": origin.name} if origin else None


__all__ = [
    "PIN_SECTION",
    "offered_tokens",
    "read_each_time",
    "schema_tokens",
    "tokens_of",
    "tool_of",
    "visible_schema_tokens",
]
