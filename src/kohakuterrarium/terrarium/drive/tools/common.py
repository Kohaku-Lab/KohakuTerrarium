"""Shared helpers of the Drive tools."""

from typing import Any

from kohakuterrarium.modules.tool.base import ToolContext, ToolResult
from kohakuterrarium.terrarium.channels.channels import DRIVE_SERVICE_KEY
from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DriveError,
    DriveIdempotencyConflictError,
    DriveNotFoundError,
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveRegistrationIncompatibleError,
    DriveRegistrationNotFoundError,
)
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveAssignment,
    DriveRecord,
)
from kohakuterrarium.terrarium.drive.policy import DriveCapability
from kohakuterrarium.terrarium.drive.standing import stop_text
from kohakuterrarium.terrarium.drive.status_change import (
    change_text,
    change_time,
    change_to_dict,
)
from kohakuterrarium.terrarium.tools.context import (
    GroupContext,
    GroupToolError,
    resolve_group_context,
)
from kohakuterrarium.terrarium.tools.permission import holds_drive_below


class DriveCall:
    """Hold the trusted runtime context for one Drive tool invocation."""

    __slots__ = (
        "manager",
        "runtime",
        "gctx",
        "caller",
        "actor",
        "graph_id",
        "is_privileged",
    )

    def __init__(self, manager: Any, runtime: Any, gctx: GroupContext) -> None:
        self.manager = manager
        self.runtime = runtime
        self.gctx = gctx
        self.caller = caller = gctx.caller
        self.actor = ActorRef("creature", caller.creature_id)
        self.graph_id = caller.graph_id
        self.is_privileged = bool(getattr(caller, "is_privileged", False))

    def holds(self, record: DriveRecord, assignment: DriveAssignment | None) -> bool:
        """Whether the Drive is the caller's own or of a creature below it."""
        found = _holders(record, assignment)
        return self.caller.creature_id in found or holds_drive_below(self.gctx, found)

    def grants(
        self, record: DriveRecord, assignment: DriveAssignment | None
    ) -> frozenset[DriveCapability]:
        """Control of the status when a creature below the caller has the Drive."""
        if holds_drive_below(self.gctx, _holders(record, assignment)):
            return frozenset({DriveCapability.TRANSITION})
        return frozenset()


def _holders(record: DriveRecord, assignment: DriveAssignment | None) -> set[str]:
    found = {record.owner.identity} if record.owner.kind == "creature" else set()
    if assignment is not None and assignment.assignee_creature_id is not None:
        found.add(assignment.assignee_creature_id)
    return found


def resolve_call(
    ctx: ToolContext | None, *, require_privileged: bool = False
) -> DriveCall:
    """Resolve the caller, engine, and graph-scoped Drive manager."""
    gctx = resolve_group_context(ctx, require_privileged=require_privileged)
    runtime = ctx.environment.get(DRIVE_SERVICE_KEY) if ctx.environment else None
    if runtime is None:
        raise GroupToolError("the Drive runtime is not enabled on this terrarium")
    manager = runtime.manager_for(gctx.caller.graph_id)
    if manager is None:
        raise GroupToolError("no Drive manager is available for this graph")
    return DriveCall(manager, runtime, gctx)


def _err(message: str) -> ToolResult:
    return ToolResult(error=message)


def _format_value(value: Any) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value) or "none"
    return str(value)


def _format_drive(summary: dict[str, Any]) -> str:
    lines = [
        f"Drive {summary['drive_id']}: {summary['title']}",
        f"Status: {summary['status']} | Kind: {summary['kind']} | Revision: {summary['revision']}",
        f"Owner: {summary['owner']} | Assignee: {_format_value(summary.get('assignee'))}",
        f"Scope: {summary['scope_type']}:{summary['scope_id']} | Priority: {summary['priority']}",
    ]
    if summary.get("last_change"):
        lines.insert(2, summary["last_change"])
    if summary.get("stopped"):
        lines.insert(2, f"Does not go on by itself: {summary['stopped']}")
    if summary.get("availability") is not None:
        lines.append(f"Availability: {summary['availability']}")
    if summary.get("durability") is not None:
        lines.append(f"Durability: {summary['durability']}")
    if summary.get("proposal") is not None:
        lines.append(f"Proposal: {summary['proposal']}")
    actions = summary.get("allowed_actions") or []
    if actions:
        lines.append(f"Allowed actions: {_format_value(actions)}")
    if summary.get("notice"):
        lines.append(f"Notice: {summary['notice']}")
    return "\n".join(lines)


def _format_payload(payload: dict[str, Any]) -> str:
    drives = payload.get("drives")
    if isinstance(drives, list):
        blocks = [_format_drive(item) for item in drives] or ["No matching drives."]
        if payload.get("not_listed"):
            blocks.append(f"Not listed: {'; '.join(payload['not_listed'])}")
        return "\n\n".join(blocks)
    if {"drive_id", "title", "status", "kind"}.issubset(payload):
        return _format_drive(payload)
    if "progress_id" in payload:
        return (
            f"Progress recorded for drive {payload['drive_id']}.\n"
            f"Progress ID: {payload['progress_id']}"
        )
    if "proposal_id" in payload:
        return (
            f"Transition proposed for drive {payload['drive_id']}: "
            f"{payload['target_status']} ({payload.get('proposal', 'pending')}).\n"
            f"Proposal ID: {payload['proposal_id']}"
        )
    if "delivery_id" in payload:
        return (
            f"Delivery {payload['delivery_id']} replayed for drive "
            f"{payload['drive_id']}."
        )
    return "\n".join(f"{key}: {_format_value(value)}" for key, value in payload.items())


def _ok(payload: dict[str, Any]) -> ToolResult:
    return ToolResult(
        output=_format_payload(payload),
        exit_code=0,
        metadata={"drive": payload},
    )


def _drive_error_result(exc: DriveError) -> ToolResult:
    """Map a typed Drive error to a distinct, model-shaped tool error."""
    if isinstance(exc, (DriveConflictError, DriveIdempotencyConflictError)):
        return _err(f"conflict: {exc}")
    if isinstance(exc, DrivePermissionError):
        return _err(f"permission denied: {exc}")
    if isinstance(
        exc,
        (
            DriveRegistrationDisabledError,
            DriveRegistrationIncompatibleError,
            DriveRegistrationNotFoundError,
        ),
    ):
        return _err(f"registration unavailable: {exc}")
    if isinstance(exc, DriveNotFoundError):
        return _err(f"not found: {exc}")
    return _err(f"invalid: {exc}")


def last_change(gctx: GroupContext, record: DriveRecord) -> str:
    """Who gave the Drive its status, and when; empty when not known."""
    change = change_to_dict(record)
    names = {cid: c.name for cid, c in gctx.engine._creatures.items()}
    text = change_text(change, names)
    return f"{text}, {change_time(change)}" if text else ""


def _record_summary(call: DriveCall, record: DriveRecord) -> dict[str, Any]:
    """Build a bounded authorized summary without exposing the raw Drive spec."""
    return {
        "drive_id": record.drive_id,
        "kind": record.kind,
        "title": record.title,
        "status": record.status.value,
        "last_change": last_change(call.gctx, record),
        "revision": record.revision,
        "scope_type": record.scope_type,
        "scope_id": record.scope_id,
        "owner": record.owner.format(),
        "priority": record.priority,
        # Durability must describe the record's graph rather than a possibly
        # mixed aggregate across the engine.
        "durability": call.runtime.durability_for(call.graph_id),
    }


async def _stopped(call: DriveCall, record: DriveRecord) -> dict[str, Any] | None:
    stopped = (await call.manager.standing(record)).stopped
    return stopped.to_dict() if stopped else None


async def _summary_with_actions(call: DriveCall, record: DriveRecord) -> dict[str, Any]:
    assignment = await call.manager.get_assignment(record.drive_id)
    summary = _record_summary(call, record)
    summary["assignee"] = (
        assignment.assignee_creature_id if assignment is not None else None
    )
    summary["stopped"] = stop_text(await _stopped(call, record))
    summary["allowed_actions"] = list(
        call.manager.allowed_actions(
            call.actor,
            record,
            assignment,
            is_privileged=call.is_privileged,
            extra_grants=call.grants(record, assignment),
        )
    )
    return summary
