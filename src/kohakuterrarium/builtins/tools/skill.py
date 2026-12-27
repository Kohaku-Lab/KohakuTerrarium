"""Expose procedural skills through the standard tool surface."""

from typing import Any

from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.skills.at_place import skill_at_place
from kohakuterrarium.skills.command import SkillCommand
from kohakuterrarium.skills.registry import SkillRegistry
from kohakuterrarium.skills.search import (
    DEFAULT_SKILL_LIST_LIMIT,
    browse_skills,
    format_skill_page,
    search_skills,
)


@register_builtin("skill")
class SkillTool(BaseTool):
    """Browse, search, or invoke a procedural skill."""

    works = "here"
    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "skill"

    @property
    def description(self) -> str:
        return (
            "Use it to browse or search skills, or load one by name and follow "
            "its instructions. Not for preview only - use info."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        registry = _lookup_skill_registry(context)
        if registry is None:
            return ToolResult(error="No procedural skill registry is available.")

        name = str(args.get("name") or "").strip()
        if not name:
            name = str(args.get("content") or "").strip()
        query = str(args.get("query") or "").strip()
        arguments = str(args.get("arguments") or args.get("args") or "").strip()

        if name and query:
            return ToolResult(error="Provide either name or query, not both.")
        if arguments and not name:
            return ToolResult(error="Provide a skill name when passing arguments.")

        if name:
            command_args = name if not arguments else f"{name} {arguments}"
            result = await SkillCommand(registry).execute(command_args, context)
            if result.error:
                return ToolResult(error=result.error)
            text, skill = result.content, registry.get(name)
            if skill is not None:
                hands = hands_of(context)
                text = await skill_at_place(hands, skill, text)
            return ToolResult(output=text, exit_code=0)

        try:
            offset = _int_arg(args.get("offset"), "offset", 0)
            limit = _int_arg(args.get("limit"), "limit", DEFAULT_SKILL_LIST_LIMIT)
        except ValueError as exc:
            return ToolResult(error=str(exc))

        page = (
            search_skills(registry, query, offset=offset, limit=limit)
            if query
            else browse_skills(registry, offset=offset, limit=limit)
        )
        return ToolResult(output=format_skill_page(page), exit_code=0)


def _int_arg(raw: Any, key: str, default: int) -> int:
    if raw is None or raw == "":
        return default
    if isinstance(raw, bool):
        raise ValueError(f"{key} must be an integer.")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        if raw.is_integer():
            return int(raw)
        raise ValueError(f"{key} must be an integer.")
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be an integer.") from exc


def _lookup_skill_registry(context: ToolContext | None) -> SkillRegistry | None:
    if context is None:
        return None

    agent = getattr(context, "agent", None)
    if agent is not None:
        registry = getattr(agent, "skills", None)
        if registry is not None:
            return registry

    session = getattr(context, "session", None)
    if session is not None:
        extra = getattr(session, "extra", None) or {}
        if isinstance(extra, dict):
            registry = extra.get("skills_registry")
            if registry is not None:
                return registry

    return None
