"""
Build function schemas and provider-native tool lists from the registry.

Framework semantics are stated once in the system prompt, never repeated per
schema: ``run_in_background`` appears only on tools that declare
``supports_background``, and sub-agent isolation is explained in the
execution-model block rather than in every ``task`` parameter.
"""

from typing import Any

from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.tools.description import fitting, names_in
from kohakuterrarium.modules.tool.doc_mode import (
    DOC_MODE_BRIEF,
    DEFAULT_DOC_MODE,
    resolve_doc_mode,
)
from kohakuterrarium.modules.tool.identity import brings_own_schema, own_schema

# Built-in schemas remain centralized so registry dispatch stays provider-agnostic.
from kohakuterrarium.llm.tools.schemas import _BUILTIN_SCHEMAS
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_BACKGROUND_ARG = {
    "type": "boolean",
    "description": "Run without waiting; the result arrives in a later turn.",
}

# For a tool whose background call first shows how it started.
_BESIDE_ARG = {
    "type": "boolean",
    "description": (
        "For a server or long work: go on once it has started; "
        "the result arrives when it ends."
    ),
}

_SUBAGENT_BACKGROUND_ARG = {
    "type": "boolean",
    "description": "Default true. Set false to wait for the result before continuing.",
}

# What a tool that describes no arguments is offered with.
GENERIC_PARAMS = {
    "type": "object",
    "properties": {
        "content": {"type": "string", "description": "Input content for the tool"}
    },
}


def _strip_descriptions(schema: Any) -> Any:
    """Return a copy of a JSON schema with every ``description`` removed."""
    if isinstance(schema, dict):
        return {
            key: _strip_descriptions(value)
            for key, value in schema.items()
            if key != "description"
        }
    if isinstance(schema, list):
        return [_strip_descriptions(item) for item in schema]
    return schema


def tool_parameters(registry: Registry, name: str) -> dict:
    """Resolve a tool's parameter schema from the builtin table or the tool."""
    tool = registry.get_tool(name)
    params = None if brings_own_schema(tool) else _BUILTIN_SCHEMAS.get(name)
    if params:
        shape = getattr(tool, "shape_parameters", None)
        return shape(params) if callable(shape) else params

    if tool:
        try:
            params = own_schema(tool)
        except Exception as e:
            logger.warning(
                "Failed to get parameters schema", tool_name=name, error=str(e)
            )
    return params or GENERIC_PARAMS


def build_tool_schemas(
    registry: Registry,
    *,
    tool_doc_mode: str = DEFAULT_DOC_MODE,
    background_jobs: bool = True,
    hidden: frozenset[str] = frozenset(),
) -> list[ToolSchema]:
    """Build callable schemas, excluding tools translated natively by providers.

    ``background_jobs`` false leaves ``run_in_background`` out of every schema.
    ``hidden`` are tools the creature does not have; no description names them.
    """
    schemas: list[ToolSchema] = []
    there = names_in(registry.list_tools(), registry.list_subagents()) - hidden

    for name in registry.list_tools():
        info = registry.get_tool_info(name)
        if not info:
            continue

        tool = registry.get_tool(name)
        if tool is not None and getattr(tool, "is_provider_native", False):
            continue

        params = tool_parameters(registry, name)

        if resolve_doc_mode(tool, tool_doc_mode) == DOC_MODE_BRIEF:
            params = _strip_descriptions(params)

        # Copy before adding framework execution controls to shared schemas.
        if (
            background_jobs
            and "properties" in params
            and getattr(tool, "supports_background", False)
        ):
            params = dict(params)
            params["properties"] = {
                **params.get("properties", {}),
                "run_in_background": dict(
                    _BESIDE_ARG
                    if getattr(tool, "moves_to_background", False)
                    else _BACKGROUND_ARG
                ),
            }

        schemas.append(
            ToolSchema(
                name=name,
                description=fitting(info.description, there),
                parameters=params,
            )
        )

    for name in registry.list_subagents():
        subagent = registry.get_subagent(name)
        desc = (
            getattr(subagent, "description", f"Sub-agent: {name}")
            if subagent
            else f"Sub-agent: {name}"
        )
        properties = {
            "task": {
                "type": "string",
                "description": "Complete, self-contained task description.",
            },
        }
        if background_jobs:
            properties["run_in_background"] = dict(_SUBAGENT_BACKGROUND_ARG)
        schemas.append(
            ToolSchema(
                name=name,
                description=fitting(desc, there),
                parameters={
                    "type": "object",
                    "properties": properties,
                    "required": ["task"],
                },
            )
        )

    logger.debug(
        "Built tool schemas",
        count=len(schemas),
        tools=[s.name for s in schemas],
    )
    return schemas


def build_provider_native_tools(registry: Registry) -> list[Any]:
    """Return registered tools that providers translate into native wire schemas."""
    out: list[Any] = []
    for name in registry.list_tools():
        tool = registry.get_tool(name)
        if tool is not None and getattr(tool, "is_provider_native", False):
            out.append(tool)
    return out
