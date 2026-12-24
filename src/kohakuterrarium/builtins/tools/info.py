"""Load detailed tool, sub-agent, or skill documentation on demand."""

from pathlib import Path
from typing import Any

from kohakuterrarium.builtin_skills import (
    get_builtin_subagent_doc,
    get_builtin_tool_doc,
    read_skill_body,
)
from kohakuterrarium.builtins.tools.registry import register_builtin
from kohakuterrarium.commands.read import _render_skill_info
from kohakuterrarium.core.tools.output import with_note
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.modules.tool.identity import takes_builtin_doc
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@register_builtin("info")
class InfoTool(BaseTool):
    """Load full documentation for a tool or sub-agent."""

    changes_nothing = True
    needs_context = True

    @property
    def tool_name(self) -> str:
        return "info"

    @property
    def description(self) -> str:
        return (
            "Use it for tool and sub-agent docs or skill previews. "
            "Not for applying a skill - use skill directly."
        )

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Load documentation; a tool that was put aside comes into the tool list."""
        result = await self._documentation(args, context)
        name = args.get("name", args.get("content", "")).strip()
        registry = getattr(getattr(context, "agent", None), "registry", None)
        ask_for = getattr(registry, "ask_for", None)
        if result.error is None and callable(ask_for) and ask_for(name):
            result.output = with_note(result.output, f"`{name}` is in your list now.")
        return result

    async def _documentation(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        """Load documentation for the named tool or sub-agent."""
        name = args.get("name", args.get("content", "")).strip()

        if not name:
            return ToolResult(
                error="Provide the name of a tool, sub-agent, procedural skill, "
                "or plugin topic (prefix:topic)."
            )

        plugins = getattr(getattr(context, "agent", None), "plugins", None)
        lookup = getattr(plugins, "lookup_doc", None)
        if callable(lookup):
            try:
                doc = lookup(name)
            except NotFoundError as exc:
                return ToolResult(error=str(exc))
            if isinstance(doc, str) and doc:
                logger.debug("Loaded plugin doc", doc_name=name)
                return ToolResult(output=doc, exit_code=0)

        registry = getattr(getattr(context, "agent", None), "registry", None)
        registered = registry.get_tool(name) if registry is not None else None
        doc = get_builtin_tool_doc(name) if takes_builtin_doc(registered) else None
        if doc:
            logger.debug("Loaded tool doc", tool_name=name)
            self._mark_manual_read(name, context)
            return ToolResult(output=doc, exit_code=0)

        doc = get_builtin_subagent_doc(name)
        if doc:
            logger.debug("Loaded subagent doc", subagent_name=name)
            return ToolResult(output=doc, exit_code=0)

        if context and hasattr(context, "working_dir"):
            for subdir in ["prompts/tools", "prompts/subagents"]:
                doc_path = Path(context.working_dir) / subdir / f"{name}.md"
                if doc_path.exists():
                    body = read_skill_body(doc_path)
                    if body is not None:
                        return ToolResult(output=body, exit_code=0)

        if context and context.agent:
            registry = context.agent.registry
            tool = registry.get_tool(name)
            if tool and hasattr(tool, "get_full_documentation"):
                fmt = context.tool_format or "native"
                doc = tool.get_full_documentation(tool_format=fmt)
                if doc:
                    logger.debug("Loaded doc from tool instance", tool_name=name)
                    self._mark_manual_read(name, context)
                    return ToolResult(output=doc, exit_code=0)

            subagent = registry.get_subagent(name)
            if subagent:
                desc = getattr(subagent, "description", "") or f"Sub-agent: {name}"
                return ToolResult(output=desc, exit_code=0)

        skill_doc = _render_skill_info(context, name)
        if skill_doc is not None:
            logger.debug("Loaded procedural skill doc", skill_name=name)
            return ToolResult(output=skill_doc, exit_code=0)

        return ToolResult(
            error=f"No documentation found for '{name}'. "
            "Check the tool/sub-agent/skill name and try again."
        )

    @staticmethod
    def _mark_manual_read(name: str, context: ToolContext | None) -> None:
        """Unlock tools that require an explicit manual read before use."""
        if not context or not context.agent:
            return
        tool = context.agent.registry.get_tool(name)
        if tool and isinstance(tool, BaseTool) and tool.require_manual_read:
            tool._manual_read = True
            logger.debug("Manual read unlocked", tool_name=name)
