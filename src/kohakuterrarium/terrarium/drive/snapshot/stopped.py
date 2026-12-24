"""Why a Drive stopped, read from its storage while no manager runs it."""

from datetime import datetime, timezone
from typing import Any

from kohakuterrarium.terrarium.drive.config import default_registrations
from kohakuterrarium.terrarium.drive.models import (
    DriveAssignment,
    DriveRecord,
    DriveStatus,
)
from kohakuterrarium.terrarium.drive.standing import Stop, ask_readiness, stop_of

_ASKED = frozenset({DriveStatus.ACTIVE, DriveStatus.BLOCKED})


async def stop_in(
    repository: Any, record: DriveRecord, assignment: DriveAssignment | None
) -> Stop | None:
    """Why ``record`` does not go on, as far as the kinds KT brings along tell."""
    if record.status not in _ASKED:
        return None
    drive_id = record.drive_id
    known = {each.kind: each for each in default_registrations()}
    deliveries = await repository.list_deliveries(drive_id)
    verdict = None
    if (registration := known.get(record.kind)) is not None:
        now = datetime.now(timezone.utc)
        verdict = ask_readiness(registration, record, {}, now, deliveries)
    proposed = any(
        one.drive_id == drive_id
        and one.expected_revision == record.revision
        and one.lifecycle_epoch == record.lifecycle_epoch
        for one in await repository.list_proposals()
    )
    return stop_of(
        record,
        deliveries,
        await repository.list_progress(drive_id),
        verdict,
        assigned=bool(assignment and assignment.assignee_creature_id),
        proposed=proposed,
    )


__all__ = ["stop_in"]
