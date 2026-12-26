"""Base of the Drive tools, which also reach the Drives on other machines."""

from enum import Enum
from typing import Any

from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolContext,
    ToolResult,
)
from kohakuterrarium.terrarium.drive.errors import DriveError
from kohakuterrarium.terrarium.drive.tools.common import (
    DriveCall,
    _drive_error_result,
    _err,
    _ok,
    resolve_call,
)
from kohakuterrarium.terrarium.drive.tools.notice import show_notice
from kohakuterrarium.terrarium.tools.across import DrivesElsewhere, link_of
from kohakuterrarium.terrarium.tools.common import HOST_SILENT
from kohakuterrarium.terrarium.tools.context import GroupToolError


class Where(Enum):
    """On which machines a call has its Drives."""

    HERE = "here"
    ELSEWHERE = "elsewhere"
    EVERYWHERE = "everywhere"


class DriveTool(BaseTool):
    """A tool on the Drives of the caller's graph.

    A Drive lives on the machine that runs its creature. A call for one that is not
    here is sent to the other machines of the graph.
    """

    works = "here"
    needs_context = True
    require_privileged = False

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.DIRECT

    async def where(self, call: DriveCall, args: dict[str, Any]) -> Where:
        """Where the Drives that ``args`` name are, as far as this machine knows."""
        drive_id = str(args.get("drive_id") or "").strip()
        if not drive_id or await call.manager.get_drive(drive_id) is not None:
            return Where.HERE
        return Where.ELSEWHERE

    async def run_for(self, call: DriveCall, args: dict[str, Any]) -> ToolResult | None:
        """Work for a creature of another machine; None when its Drive is not here."""
        if await self.where(call, args) is Where.ELSEWHERE:
            return None
        return await self._work(call, args)

    async def _execute(
        self, args: dict[str, Any], context: ToolContext | None = None
    ) -> ToolResult:
        try:
            call = resolve_call(context, require_privileged=self.require_privileged)
        except GroupToolError as exc:
            return _err(str(exc))
        link = link_of(call.gctx)
        where = await self.where(call, args) if link is not None else Where.HERE
        if where is Where.HERE:
            return await self._work(call, args)
        others = await link.drives(call.caller, self.tool_name, args)
        if others is None:
            others = DrivesElsewhere([], [], [HOST_SILENT])
        for card in others.cards:
            await show_notice(call.caller, card)
        if where is Where.EVERYWHERE:
            return _joined(await self._work(call, args), others)
        if others.results:
            return others.results[0]
        own = await self._work(call, args)
        if own.error and others.missing:
            return _err(f"{own.error}. Not asked: {'; '.join(others.missing)}")
        return own

    async def _work(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        try:
            return await self._run(call, args)
        except GroupToolError as exc:
            return _err(str(exc))
        except DriveError as exc:
            return _drive_error_result(exc)

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        """Do the work on the Drives of this machine."""
        raise NotImplementedError


def _joined(own: ToolResult, others: DrivesElsewhere) -> ToolResult:
    """One list of the Drives here and on the other machines."""
    if own.error:
        return own
    drives = list(own.metadata["drive"]["drives"])
    missing = list(others.missing)
    for result in others.results:
        if result.error:
            missing.append(result.error)
        else:
            drives += result.metadata["drive"]["drives"]
    payload: dict[str, Any] = {"drives": drives, "count": len(drives)}
    if missing:
        payload["not_listed"] = missing
    return _ok(payload)


__all__ = ["DriveTool", "Where"]
