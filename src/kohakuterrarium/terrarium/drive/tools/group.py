"""Expose graph-scoped Drive administration to privileged creatures.

Privileged creatures use this graph-scoped counterpart to the self-service tools
to create and administer Drives within their own graph. Caller identity and
privilege come from trusted group context, while the Drive manager rechecks ACL
for every operation.
"""

from typing import Any

from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.terrarium.drive.errors import DriveError
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveRecord
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DriveQuery
from kohakuterrarium.terrarium.drive.tools.base import DriveTool, Where
from kohakuterrarium.terrarium.drive.tools.common import (
    DriveCall,
    _drive_error_result,
    _err,
    _ok,
    last_change,
)
from kohakuterrarium.terrarium.drive.tools.notice import (
    note_running_again,
    stopped_by_user,
)
from kohakuterrarium.terrarium.tools.context import (
    GroupToolError,
    resolve_group_target,
)

_ACTIONS = frozenset(
    {
        "create",
        "list",
        "assign",
        "unassign",
        "transfer_owner",
        "wake",
        "retire",
        "replay",
    }
)


async def _summary(call: DriveCall, record: DriveRecord) -> dict[str, Any]:
    assignment = await call.manager.get_assignment(record.drive_id)
    availability = call.runtime.snapshot.availability_for(record)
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
        # Durability must describe the caller's graph rather than a mixed engine
        # aggregate.
        "durability": call.runtime.durability_for(call.graph_id),
        "availability": availability.value,
        "assignee": (
            assignment.assignee_creature_id if assignment is not None else None
        ),
        "allowed_actions": list(
            call.manager.allowed_actions(
                call.actor, record, assignment, is_privileged=True
            )
        ),
    }


def _assignee(call: DriveCall, name: str) -> str:
    """The id of a creature that can get a Drive of this machine."""
    target = resolve_group_target(call.gctx, name)
    if target.graph_id != call.graph_id:
        raise GroupToolError(
            f"{target.name!r} runs on machine {target.machine!r} and this drive does "
            "not; a drive goes only to a creature on its own machine"
        )
    return target.creature_id


def _int_or_none(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class GroupDriveTool(DriveTool):
    """Privileged graph-scoped Drive administration (single dispatch tool)."""

    require_privileged = True

    @property
    def tool_name(self) -> str:
        return "group_drive"

    @property
    def description(self) -> str:
        return (
            "Administer all drives of the group. Use it to give one to another "
            "creature, or to wake one that waits, was paused or cancelled."
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": sorted(_ACTIONS)},
                "drive_id": {"type": "string"},
                "delivery_id": {"type": "string"},
                "title": {"type": "string"},
                "kind": {"type": "string"},
                "spec": {"type": "object"},
                "assignee": {"type": "string"},
                "new_owner": {"type": "string"},
                "priority": {"type": "integer"},
                "expected_revision": {"type": "integer"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["action"],
        }

    async def where(self, call: DriveCall, args: dict[str, Any]) -> Where:
        action = (args.get("action") or "").strip().lower()
        assignee = str(args.get("assignee") or "").strip()
        if action == "list":
            return Where.EVERYWHERE
        if action != "create" or not assignee:
            return await super().where(call, args)
        try:
            _assignee(call, assignee)
        except GroupToolError:
            return Where.ELSEWHERE
        return Where.HERE

    async def _run(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        action = (args.get("action") or "").strip().lower()
        match action:
            case "create":
                return await self._create(call, args)
            case "list":
                return await self._list(call, args)
            case "assign":
                return await self._assign(call, args)
            case "unassign":
                return await self._unassign(call, args)
            case "transfer_owner":
                return await self._transfer_owner(call, args)
            case "wake":
                return await self._wake(call, args)
            case "retire":
                return await self._retire(call, args)
            case "replay":
                return await self._replay(call, args)
        return _err(f"unknown action {action!r}; use one of {sorted(_ACTIONS)}")

    async def _create(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        title = (args.get("title") or "").strip()
        if not title:
            return _err("'title' is required for create")
        spec = args.get("spec") or {}
        if not isinstance(spec, dict):
            return _err("'spec' must be an object")
        assignee_id = None
        raw_assignee = (args.get("assignee") or "").strip()
        if raw_assignee:
            assignee_id = _assignee(call, raw_assignee)
        request = CreateDriveRequest(
            kind=(args.get("kind") or "generic").strip(),
            title=title,
            scope_type="graph",
            scope_id=call.graph_id,
            owner=call.actor,
            owner_scope="graph",
            created_by=call.actor,
            spec=spec,
            priority=(
                args.get("priority", 0)
                if _int_or_none(args.get("priority")) is not None
                else 0
            ),
            assignee_creature_id=assignee_id,
            idempotency_key=(args.get("idempotency_key") or None),
        )
        record = await call.manager.create_drive(
            request, actor=call.actor, graph_id=call.graph_id, is_privileged=True
        )
        return _ok(await _summary(call, record))

    async def _list(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        records = await call.manager.list_drives(DriveQuery(graph_id=call.graph_id))
        summaries = [await _summary(call, r) for r in records]
        return _ok({"drives": summaries, "count": len(summaries)})

    async def _require_in_graph(
        self, call: DriveCall, drive_id: str
    ) -> ToolResult | None:
        """Require a Drive to belong to the privileged caller's graph."""
        records = await call.manager.list_drives(DriveQuery(graph_id=call.graph_id))
        if not any(r.drive_id == drive_id for r in records):
            return _err(f"drive {drive_id!r} is not in your graph")
        return None

    async def _assign(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id, rev, err = self._id_and_rev(args)
        if err is not None:
            return err
        guard = await self._require_in_graph(call, drive_id)
        if guard is not None:
            return guard
        raw_assignee = (args.get("assignee") or "").strip()
        if not raw_assignee:
            return _err("'assignee' is required for assign")
        record = await call.manager.assign(
            drive_id,
            _assignee(call, raw_assignee),
            call.graph_id,
            expected_revision=rev,
            actor=call.actor,
            is_privileged=True,
        )
        return _ok(await _summary(call, record))

    async def _unassign(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id, rev, err = self._id_and_rev(args)
        if err is not None:
            return err
        guard = await self._require_in_graph(call, drive_id)
        if guard is not None:
            return guard
        record = await call.manager.unassign(
            drive_id, expected_revision=rev, actor=call.actor, is_privileged=True
        )
        return _ok(await _summary(call, record))

    async def _transfer_owner(
        self, call: DriveCall, args: dict[str, Any]
    ) -> ToolResult:
        drive_id, rev, err = self._id_and_rev(args)
        if err is not None:
            return err
        guard = await self._require_in_graph(call, drive_id)
        if guard is not None:
            return guard
        raw_owner = (args.get("new_owner") or "").strip()
        if not raw_owner:
            return _err("'new_owner' (an actor ref like 'creature:<id>') is required")
        try:
            new_owner = ActorRef.parse(raw_owner)
        except DriveError as exc:
            return _drive_error_result(exc)
        record = await call.manager.transfer_owner(
            drive_id,
            new_owner,
            expected_revision=rev,
            actor=call.actor,
            is_privileged=True,
        )
        return _ok(await _summary(call, record))

    async def _wake(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id = (args.get("drive_id") or "").strip()
        if not drive_id:
            return _err("'drive_id' is required")
        guard = await self._require_in_graph(call, drive_id)
        if guard is not None:
            return guard
        stopped = stopped_by_user(await call.manager.repository.list_audit(drive_id))
        record = await call.manager.wake_drive(
            drive_id,
            actor=call.actor,
            expected_revision=_int_or_none(args.get("expected_revision")),
            is_privileged=True,
        )
        summary = await _summary(call, record)
        summary["notice"] = await note_running_again(call.caller, record, stopped)
        return _ok(summary)

    async def _retire(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id, rev, err = self._id_and_rev(args)
        if err is not None:
            return err
        guard = await self._require_in_graph(call, drive_id)
        if guard is not None:
            return guard
        record = await call.manager.retire_drive(
            drive_id, expected_revision=rev, actor=call.actor, is_privileged=True
        )
        return _ok(await _summary(call, record))

    async def _replay(self, call: DriveCall, args: dict[str, Any]) -> ToolResult:
        drive_id = (args.get("drive_id") or "").strip()
        delivery_id = (args.get("delivery_id") or "").strip()
        if not drive_id or not delivery_id:
            return _err("'drive_id' and 'delivery_id' are required for replay")
        guard = await self._require_in_graph(call, drive_id)
        if guard is not None:
            return guard
        deliveries = await call.manager.list_deliveries(drive_id)
        if not any(d.delivery_id == delivery_id for d in deliveries):
            return _err(f"delivery {delivery_id!r} is not on drive {drive_id!r}")
        delivery = await call.manager.replay_dead_letter(
            delivery_id, actor=call.actor, is_privileged=True
        )
        return _ok({"delivery_id": delivery.delivery_id, "drive_id": delivery.drive_id})

    def _id_and_rev(self, args: dict[str, Any]) -> tuple[str, int, ToolResult | None]:
        drive_id = (args.get("drive_id") or "").strip()
        rev = _int_or_none(args.get("expected_revision"))
        if not drive_id or rev is None:
            return (
                "",
                0,
                _err(
                    "'drive_id' and integer 'expected_revision' are required; "
                    "action 'list' shows both"
                ),
            )
        return drive_id, rev, None


def build_group_drive_tools() -> list[BaseTool]:
    """Create privileged Drive tools in prompt injection order."""
    return [GroupDriveTool()]


GROUP_DRIVE_TOOL_NAMES: tuple[str, ...] = ("group_drive",)


__all__ = [
    "GROUP_DRIVE_TOOL_NAMES",
    "GroupDriveTool",
    "build_group_drive_tools",
]
