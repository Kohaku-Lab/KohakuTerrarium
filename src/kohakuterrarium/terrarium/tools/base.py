"""Base classes of the group tools."""

from typing import Any

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.terrarium.tools.common import (
    err,
    resolve_or_error,
    resolve_target_or_error,
)
from kohakuterrarium.terrarium.tools.context import GroupContext
from kohakuterrarium.terrarium.tools.permission import lifecycle_refusal


class GroupTool(BaseTool):
    """A tool that acts on the caller's graph and answers in the same turn."""

    needs_context = True

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        gctx, failed = resolve_or_error(context)
        return failed if gctx is None else await self._run(gctx, args)

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        """Do the work for a caller resolved in its live graph."""
        raise NotImplementedError


class MemberTool(GroupTool):
    """A group tool that changes the lifecycle of one member."""

    #: What the tool does to the member, as the model reads it in a refusal.
    verb = ""

    def verb_of(self, args: dict[str, Any]) -> str:
        """:attr:`verb`, for a tool that does one of several things."""
        return self.verb

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {"creature_id": {"type": "string"}},
            "required": ["creature_id"],
        }

    async def _run(self, gctx: GroupContext, args: dict[str, Any]) -> ToolResult:
        ident = str(args.get("creature_id") or "").strip()
        target, failed = resolve_target_or_error(gctx, ident)
        if failed is not None:
            return failed
        refusal = lifecycle_refusal(gctx, target, self.verb_of(args))
        if refusal:
            return err(refusal)
        try:
            return await self._act(gctx, target, args)
        except Exception as exc:
            return err(f"{self.verb_of(args)} failed: {exc}")

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        """Change ``target``, which the caller may change."""
        raise NotImplementedError
