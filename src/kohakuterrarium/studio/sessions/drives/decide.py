"""What the user decides about a Drive that stopped: it goes on, or it is done."""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.drive.errors import (
    DriveNotFoundError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.goal import BUDGET_OF
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import DrivePatch
from kohakuterrarium.terrarium.drive.service.serde import detail
from kohakuterrarium.terrarium.drive.service.wire import DriveView

if TYPE_CHECKING:
    # Runtime import would cycle through the engine and built-in Drive command.
    from kohakuterrarium.terrarium.service.service import TerrariumService


async def go_on_record(
    service: "TerrariumService",
    drive_id: str,
    *,
    actor: ActorRef,
    more: int | None = None,
    is_privileged: bool = False,
    graph_id: str | None = None,
) -> dict[str, Any]:
    """Give a Drive its next turn now, whatever it stopped for.

    ``more`` is added to a budget that is used up: runs, tool calls or seconds. An end
    its creature proposed is turned down by it, and of a money limit that holds its
    creature it allows as much again; an ``UnansweredError`` says that the machine with
    that limit cannot be asked.
    """
    who = {"actor": actor, "is_privileged": is_privileged}
    view = await _view(service, drive_id, graph_id, who)
    stopped = view.stopped or {}
    if stopped.get("reason") == "money":
        cid = view.assignee_creature_id
        asked = {"creature_id": cid, "more": True}
        await service.node_call("creatures.go_on", asked, creature=cid)
        return detail(await _view(service, drive_id, graph_id, who), **who)
    if key := BUDGET_OF.get(stopped.get("reason", "")):
        if not more:
            raise DriveValidationError(
                "its budget is used up: say how much more it gets"
            )
        view = await service.update_drive(
            drive_id,
            DrivePatch(spec=_with_more(view.record.spec, key, stopped["used"], more)),
            expected_revision=view.record.revision,
            **who,
        )
    elif view.pending_proposal_id is not None:
        view = await service.transition_drive(
            drive_id,
            DriveStatus.BLOCKED,
            expected_revision=view.record.revision,
            **who,
        )
    view = await service.wake_drive(
        drive_id, expected_revision=view.record.revision, **who
    )
    return detail(view, **who)


async def finish_record(
    service: "TerrariumService",
    drive_id: str,
    *,
    actor: ActorRef,
    is_privileged: bool = False,
    operator: bool = False,
    graph_id: str | None = None,
) -> dict[str, Any]:
    """End a Drive as done because the user says so."""
    who = {"actor": actor, "is_privileged": is_privileged}
    view = await _view(service, drive_id, graph_id, who)
    result: Any = {"proposal_id": view.pending_proposal_id}
    if view.pending_proposal_id is None:
        result = await service.propose_drive_transition(
            drive_id,
            DriveStatus.COMPLETED,
            evidence={"decided_by": actor.format()},
            expected_revision=view.record.revision,
            **who,
        )
    if not isinstance(result, DriveView):
        result = await service.approve_drive_proposal(
            result["proposal_id"],
            operator=operator,
            drive_id=drive_id,
            graph_id=graph_id,
            **who,
        )
    return detail(result, **who)


async def _view(
    service: "TerrariumService",
    drive_id: str,
    graph_id: str | None,
    who: dict[str, Any],
) -> DriveView:
    if graph_id is not None:
        await service.assert_drive_in_graph(drive_id, graph_id, **who)
    view = await service.get_drive(drive_id, **who)
    if view is None:
        raise DriveNotFoundError(f"no Drive {drive_id!r}")
    return view


def _with_more(
    spec: dict[str, Any], key: str, used: float, more: int
) -> dict[str, Any]:
    """``spec`` with room for ``more`` on top of what was ``used``."""
    budgets = dict(spec.get("budgets") or {})
    budgets[key] = max(int(used), int(budgets.get(key) or 0)) + more
    return {**spec, "budgets": budgets}


__all__ = ["finish_record", "go_on_record"]
