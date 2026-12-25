"""Where a Drive stands beyond its status: when it goes on, or why it does not."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.terrarium.drive.models import (
    DriveAssignment,
    DriveDelivery,
    DriveRecord,
    DriveStatus,
)
from kohakuterrarium.terrarium.drive.policy import wake_conditions_met
from kohakuterrarium.terrarium.drive.requests import DriveQuery
from kohakuterrarium.terrarium.drive.standing import (
    LIVE_DELIVERY_STATES,
    Stop,
    ask_readiness,
    stop_of,
)

_ASKED = frozenset({DriveStatus.ACTIVE, DriveStatus.BLOCKED})


@dataclass(frozen=True)
class Standing:
    """What a Drive waits for, when it has its next turn after a pause, or why it has none."""

    goes_on_at: datetime | None = None
    # The work its creature gave away, each with ``kind`` and ``name``.
    waits_for: tuple[dict[str, Any], ...] = ()
    stopped: Stop | None = None


class ManagerStandingMixin:
    """Tells how each Drive stands, and which of them need the user."""

    def _init_standing_state(
        self, on_stopped: Callable[[list[dict[str, Any]]], None] | None
    ) -> None:
        self._on_stopped = on_stopped
        # The Drives last told to need the user; None before the first round.
        self._stopped_told: list[dict[str, Any]] | None = None

    async def standing(self, record: DriveRecord) -> Standing:
        """How ``record`` stands now."""
        if record.status not in _ASKED:
            return Standing()
        assignment = await self._repo.get_assignment(record.drive_id)
        assigned = bool(assignment and assignment.assignee_creature_id)
        entry = self._snapshot.for_kind(record.kind) if self._snapshot else None
        registration = entry.registration if entry and entry.available else None
        deliveries = await self._repo.list_deliveries(record.drive_id)
        verdict = None
        if callable(getattr(registration, "readiness", None)):
            deps = await self._dependency_statuses(record)
            try:
                verdict = ask_readiness(
                    registration, record, deps, self._clock(), deliveries
                )
            except Exception:  # The next round blocks the drive for it.
                return Standing()
        proposed = self.pending_proposal_id(record) is not None
        stopped = stop_of(
            record,
            deliveries,
            await self._repo.list_progress(record.drive_id),
            verdict,
            assigned=assigned,
            proposed=proposed,
            held=self._held(assignment),
        )
        if stopped or not assigned or not getattr(verdict, "re_arm", False):
            return Standing(stopped=stopped)
        if any(d.state in LIVE_DELIVERY_STATES for d in deliveries):
            return Standing()
        if record.drive_id in self._waits:
            named = self._sink.waited_for(assignment.assignee_creature_id)
            return Standing(waits_for=tuple(named))
        return Standing(goes_on_at=self._next_turn(record, assignment, deliveries))

    def _held(self, assignment: DriveAssignment | None) -> StopTurn | None:
        """The limit that holds back the creature of a drive."""
        look = getattr(self._sink, "held_by", None)
        if look is None or not (assignment and assignment.assignee_creature_id):
            return None
        return look(assignment.assignee_creature_id)

    async def _would_go_on(self, record: DriveRecord) -> bool:
        """Whether ``record`` gets a further turn that nobody has to ask for."""
        deliveries = await self._repo.list_deliveries(record.drive_id)
        if any(each.state in LIVE_DELIVERY_STATES for each in deliveries):
            return True
        if self.pending_proposal_id(record) is not None:
            return False
        entry = self._snapshot.for_kind(record.kind) if self._snapshot else None
        registration = entry.registration if entry and entry.available else None
        if not callable(getattr(registration, "readiness", None)):
            return False
        deps, now = await self._dependency_statuses(record), self._clock()
        try:
            verdict = ask_readiness(registration, record, deps, now, deliveries)
        except Exception:  # The next round blocks the drive for it.
            return False
        re_arms = bool(getattr(verdict, "re_arm", False))
        return re_arms and wake_conditions_met(record, now, deps)

    def _next_turn(
        self,
        record: DriveRecord,
        assignment: DriveAssignment,
        deliveries: tuple[DriveDelivery, ...],
    ) -> datetime | None:
        """The end of the pause after turns with nothing done; None without one."""
        ended = [d.acknowledged_at for d in deliveries if d.acknowledged_at]
        if not ended:
            return None
        pause = self._pause_of(record, assignment, deliveries)
        when = max(ended) + timedelta(seconds=pause)
        return when if when > self._clock() else None

    async def _tell_stopped(self) -> None:
        """After a round: say which Drives need the user, when that is new."""
        if self._on_stopped is None:
            return
        rows = []
        for record in await self._repo.list_drives(DriveQuery(statuses=_ASKED)):
            stopped = (await self.standing(record)).stopped
            assignment = await self._repo.get_assignment(record.drive_id)
            if stopped is None or not stopped.asks or assignment is None:
                continue
            rows.append(
                {
                    "drive_id": record.drive_id,
                    "title": record.title,
                    "creature_id": assignment.assignee_creature_id,
                    **stopped.to_dict(),
                }
            )
        if rows != self._stopped_told:
            self._stopped_told = rows
            self._on_stopped(rows)


__all__ = ["ManagerStandingMixin", "Standing"]
