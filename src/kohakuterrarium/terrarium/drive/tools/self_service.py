"""Expose identity-safe self-service Drive tools to creatures.

Each tool derives its actor from trusted execution context and delegates
authorization to the graph's Drive manager. Concise text is returned to the
model while structured payloads remain available in :class:`ToolResult` metadata.
"""

from typing import Any

from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.terrarium.drive.errors import (
    DriveError,
    DrivePermissionError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.models import DriveRecord, DriveStatus
from kohakuterrarium.terrarium.drive.requests import (
    CreateDriveRequest,
    DrivePatch,
    DriveQuery,
)
from kohakuterrarium.terrarium.drive.tools.base import DriveTool, Where
from kohakuterrarium.terrarium.drive.tools.common import (
    DriveCall,
    _drive_error_result,
    _err,
    _ok,
    _summary_with_actions,
)
from kohakuterrarium.terrarium.drive.tools.notice import (
    note_running_again,
    stopped_by_user,
)

# Terminal states require proposal verification; administrative retirement is
# intentionally absent from the self-service surface.
_TERMINAL_TARGETS = frozenset({DriveStatus.COMPLETED, DriveStatus.FAILED})
_TRANSITION_TARGETS = frozenset(
    {
        DriveStatus.ACTIVE,
        DriveStatus.WAITING,
        DriveStatus.BLOCKED,
        DriveStatus.PAUSED,
        DriveStatus.CANCELLED,
        DriveStatus.DRAFT,
    }
)


def _unknown(drive_id: str) -> str:
    return f"not found: no drive {drive_id!r}; drive_status without an id lists yours"


async def _needs_revision(call: DriveCall, drive_id: str) -> str:
    """The error of a change without a revision; it names the one the drive has."""
    record = await call.manager.get_drive(drive_id)
    if record is None:
        return _unknown(drive_id)
    return f"'expected_revision' is required; {drive_id} is at {record.revision}"


class DriveCreateTool(DriveTool):
    """Create a caller-owned, caller-scoped Drive of an enabled kind."""

    @property
    def tool_name(self) -> str:
        return "drive_create"

    @property
    def description(self) -> str:
        return (
            "Create a durable commitment of your own that starts turns of yours until "
            "it is over. Use it for a goal that goes beyond this turn. Not for steps of "
            "the work at hand - use memory."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "description": (
                        "'goal' for what a person should follow: the user has /goal "
                        "for it. 'generic' (the default) is an instruction in spec."
                    ),
                },
                "title": {"type": "string"},
                "spec": {
                    "type": "object",
                    "description": (
                        "For 'goal' the fields below; for other kinds what you like."
                    ),
                    "properties": {
                        "objective": {
                            "type": "string",
                            "description": ("Required: what to reach."),
                        },
                        "autonomy": {
                            "type": "string",
                            "enum": ["manual", "continue_when_ready"],
                            "description": (
                                "continue_when_ready: the goal goes on by itself. "
                                "manual (default): each turn needs a wake."
                            ),
                        },
                        "success_criteria": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": ("What shows that it is reached."),
                        },
                        "constraints": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "What to respect on the way.",
                        },
                        "completion_policy": {
                            "type": "string",
                            "enum": ["self_propose", "user_confirm", "verifier"],
                            "description": "Who decides that it is reached; default self_propose.",
                        },
                        "budgets": {
                            "type": "object",
                            "description": (
                                "Limits; it stops going on when one is spent."
                            ),
                            "properties": {
                                "max_turns": {"type": "integer"},
                                "max_tool_calls": {"type": "integer"},
                                "max_walltime_s": {"type": "integer"},
                            },
                        },
                    },
                },
                "priority": {"type": "integer"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["title"],
        }

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        title = (args.get("title") or "").strip()
        if not title:
            return _err("'title' is required")
        kind = (args.get("kind") or "generic").strip()
        spec = args.get("spec") or {}
        if not isinstance(spec, dict):
            return _err("'spec' must be an object")
        priority = args.get("priority", 0)
        if not isinstance(priority, int) or isinstance(priority, bool):
            return _err("'priority' must be an integer")
        # Ownership, scope, and assignment come only from trusted caller context;
        # tool arguments cannot claim another identity.
        request = CreateDriveRequest(
            kind=kind,
            title=title,
            scope_type="creature",
            scope_id=call.caller.creature_id,
            owner=call.actor,
            owner_scope="creature",
            created_by=call.actor,
            spec=spec,
            priority=priority,
            assignee_creature_id=call.caller.creature_id,
            idempotency_key=(args.get("idempotency_key") or None),
        )
        try:
            record = await call.manager.create_drive(
                request,
                actor=call.actor,
                graph_id=call.graph_id,
                is_privileged=call.is_privileged,
            )
        except DriveValidationError as exc:
            if kind == "goal":
                return _err(
                    f"invalid goal spec: {exc}; kind='goal' requires a spec with "
                    "a non-empty 'objective' — e.g. spec={'objective': '...', "
                    "'autonomy': 'continue_when_ready'}"
                )
            return _drive_error_result(exc)
        except DriveError as exc:
            return _drive_error_result(exc)
        return _ok(await _summary_with_actions(call, record))


class DriveStatusTool(DriveTool):
    """List the Drives of the caller and its team, or get one by id."""

    @property
    def tool_name(self) -> str:
        return "drive_status"

    @property
    def description(self) -> str:
        return (
            "List your drives and your team's, or one by id. Use it when you need the "
            "state or revision of a drive."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {"drive_id": {"type": "string"}},
        }

    async def where(self, call: DriveCall, args: dict[str, Any]) -> Where:
        if not (args.get("drive_id") or "").strip():
            return Where.EVERYWHERE
        return await super().where(call, args)

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id = (args.get("drive_id") or "").strip()
        if drive_id:
            record = await call.manager.get_drive(drive_id)
            if record is None:
                return _err(_unknown(drive_id))
            return _ok(await _summary_with_actions(call, record))
        summaries = []
        for record in await call.manager.list_drives(DriveQuery()):
            assignment = await call.manager.get_assignment(record.drive_id)
            if call.holds(record, assignment):
                summaries.append(await _summary_with_actions(call, record))
        return _ok({"drives": summaries, "count": len(summaries)})


class DriveUpdateTool(DriveTool):
    """Update a caller-owned Drive under optimistic concurrency."""

    @property
    def tool_name(self) -> str:
        return "drive_update"

    @property
    def description(self) -> str:
        return (
            "Change title, spec or priority of a drive you own. Use it when the goal "
            "itself changed. Not for its status - use drive_transition."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "drive_id": {"type": "string"},
                "expected_revision": {"type": "integer"},
                "title": {"type": "string"},
                "spec": {"type": "object"},
                "priority": {"type": "integer"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["drive_id", "expected_revision"],
        }

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id = (args.get("drive_id") or "").strip()
        expected_revision = args.get("expected_revision")
        if (
            not drive_id
            or not isinstance(expected_revision, int)
            or isinstance(expected_revision, bool)
        ):
            return _err(
                await _needs_revision(call, drive_id)
                if drive_id
                else "'drive_id' and integer 'expected_revision' are required"
            )
        patch_kwargs: dict[str, Any] = {}
        if "title" in args:
            patch_kwargs["title"] = args["title"]
        if "spec" in args:
            patch_kwargs["spec"] = args["spec"]
        if "priority" in args:
            patch_kwargs["priority"] = args["priority"]
        try:
            patch = DrivePatch(**patch_kwargs)
        except DriveError as exc:
            return _drive_error_result(exc)
        if patch.is_empty():
            return _err("no updatable fields supplied (title / spec / priority)")
        try:
            record = await call.manager.update_drive(
                drive_id,
                patch,
                expected_revision=expected_revision,
                actor=call.actor,
                idempotency_key=(args.get("idempotency_key") or None),
                is_privileged=call.is_privileged,
            )
        except DriveError as exc:
            return _drive_error_result(exc)
        return _ok(await _summary_with_actions(call, record))


class DriveReportTool(DriveTool):
    """Append progress/evidence to an owned or assigned Drive."""

    @property
    def tool_name(self) -> str:
        return "drive_report"

    @property
    def description(self) -> str:
        return (
            "Record progress on a drive of yours, with evidence. Use it after a "
            "material step or when something blocks you."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "drive_id": {"type": "string"},
                "summary": {"type": "string"},
                "evidence": {"type": "object"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["drive_id", "summary"],
        }

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id = (args.get("drive_id") or "").strip()
        summary = args.get("summary")
        if not drive_id or not isinstance(summary, str):
            return _err("'drive_id' and string 'summary' are required")
        evidence = args.get("evidence")
        if evidence is not None and not isinstance(evidence, dict):
            return _err("'evidence' must be an object")
        try:
            progress = await call.manager.report_progress(
                drive_id,
                summary=summary,
                evidence=evidence,
                actor=call.actor,
                idempotency_key=(args.get("idempotency_key") or None),
                is_privileged=call.is_privileged,
            )
        except DriveError as exc:
            return _drive_error_result(exc)
        return _ok({"progress_id": progress.progress_id, "drive_id": drive_id})


class DriveTransitionTool(DriveTool):
    """Drive a control transition, or propose a terminal one for verification."""

    @property
    def tool_name(self) -> str:
        return "drive_transition"

    @property
    def description(self) -> str:
        return (
            "Set the status of a drive of yours or your team, or of one assigned to "
            "you. Use it when one is reached, has to wait, or should run again."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "drive_id": {"type": "string"},
                "status": {
                    "type": "string",
                    "enum": [
                        "draft",
                        "active",
                        "waiting",
                        "blocked",
                        "paused",
                        "cancelled",
                        "completed",
                        "failed",
                    ],
                    "description": (
                        "active: runs again. blocked: you need the user. "
                        "completed, failed: a proposal with evidence."
                    ),
                },
                "expected_revision": {
                    "type": "integer",
                    "description": (
                        "The revision drive_status gives; needed for every status "
                        "but completed and failed."
                    ),
                },
                "reason": {"type": "string"},
                "evidence": {
                    "type": "object",
                    "description": "What shows it, for completed and failed.",
                },
            },
            "required": ["drive_id", "status"],
        }

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id = (args.get("drive_id") or "").strip()
        status_raw = (args.get("status") or "").strip().lower()
        if not drive_id or not status_raw:
            return _err("'drive_id' and 'status' are required")
        try:
            target = DriveStatus(status_raw)
        except ValueError:
            return _err(
                f"unknown status {status_raw!r}; use one of draft, active, "
                "waiting, blocked, paused, cancelled, completed, failed"
            )
        expected_revision = args.get("expected_revision")
        if expected_revision is not None and (
            not isinstance(expected_revision, int)
            or isinstance(expected_revision, bool)
        ):
            return _err("'expected_revision' must be an integer")
        if target in _TERMINAL_TARGETS:
            return await self._propose(call, drive_id, target, args, expected_revision)
        if target not in _TRANSITION_TARGETS:
            return _err(
                f"status {status_raw!r} is not a self-service transition target"
            )
        if expected_revision is None:
            return _err(await _needs_revision(call, drive_id))
        try:
            current = await call.manager.get_drive(drive_id)
            assignment = await call.manager.get_assignment(drive_id)
            grants = call.grants(current, assignment) if current else frozenset()
            stopped = stopped_by_user(
                await call.manager.repository.list_audit(drive_id)
            )
            record = await call.manager.transition(
                drive_id,
                target,
                expected_revision=expected_revision,
                actor=call.actor,
                status_reason=(args.get("reason") or None),
                is_privileged=call.is_privileged,
                extra_grants=grants,
            )
        except DrivePermissionError as exc:
            return _err(
                f"permission denied: {exc}; on a drive you are assigned but do "
                "not own you may set 'active', 'waiting' or 'blocked' (use "
                "'blocked' when you need the user)"
            )
        except DriveError as exc:
            return _drive_error_result(exc)
        summary = await _summary_with_actions(call, record)
        summary["notice"] = await note_running_again(call.caller, record, stopped)
        return _ok(summary)

    async def _propose(
        self,
        call: DriveCall,
        drive_id: str,
        target: DriveStatus,
        args: dict[str, Any],
        expected_revision: int | None,
    ) -> ToolResult:
        evidence = args.get("evidence")
        if evidence is not None and not isinstance(evidence, dict):
            return _err("'evidence' must be an object")
        try:
            result = await call.manager.propose_transition(
                drive_id,
                target,
                actor=call.actor,
                evidence=evidence,
                reason=(args.get("reason") or None),
                expected_revision=expected_revision,
                is_privileged=call.is_privileged,
            )
        except DriveError as exc:
            return _drive_error_result(exc)
        if isinstance(result, DriveRecord):
            summary = await _summary_with_actions(call, result)
            summary["proposal"] = "accepted"
            return _ok(summary)
        return _ok(
            {
                "proposal_id": result.proposal_id,
                "drive_id": drive_id,
                "target_status": target.value,
                "proposal": "pending",
            }
        )


def build_self_service_tools() -> list[BaseTool]:
    """Create the self-service Drive tools in prompt injection order."""
    return [
        DriveCreateTool(),
        DriveStatusTool(),
        DriveUpdateTool(),
        DriveReportTool(),
        DriveTransitionTool(),
    ]


SELF_SERVICE_TOOL_NAMES: tuple[str, ...] = (
    "drive_create",
    "drive_status",
    "drive_update",
    "drive_report",
    "drive_transition",
)


__all__ = [
    "SELF_SERVICE_TOOL_NAMES",
    "DriveCreateTool",
    "DriveReportTool",
    "DriveStatusTool",
    "DriveTransitionTool",
    "DriveUpdateTool",
    "build_self_service_tools",
]
