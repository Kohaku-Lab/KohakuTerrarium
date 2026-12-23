"""Base classes of the group tools."""

from typing import Any

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.terrarium.tools.across import link_of
from kohakuterrarium.terrarium.tools.changes import ChangeRefused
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
    #: The host runs it for a graph on several machines, with the same rules.
    across = False

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        gctx, failed = resolve_or_error(context)
        if gctx is None:
            return failed
        link = link_of(gctx) if self.across else None
        done = await link.act(gctx.caller, self.tool_name, args) if link else None
        return done or await self._run(gctx, args)

    def only_reads(self, args: dict[str, Any]) -> bool:
        """Whether the call changes nothing, so that it waits for no change."""
        return False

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
        away = gctx.changes.out_of_reach([target])
        if away:
            return err(away)
        try:
            return await self._act(gctx, target, args)
        except ChangeRefused as exc:
            return err(str(exc))
        except Exception as exc:
            return err(f"{self.verb_of(args)} failed: {exc}")

    async def _act(
        self, gctx: GroupContext, target: Any, args: dict[str, Any]
    ) -> ToolResult:
        """Change ``target``, which the caller may change."""
        raise NotImplementedError
