"""Who changed a Drive's status, in words: ``terrarium/drive/status_change.py``."""

from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.terrarium.drive.models import (
    SYSTEM_ACTOR,
    USER_INTERRUPTED_REASON,
    ActorRef,
    DriveStatus as S,
    with_status,
)
from kohakuterrarium.terrarium.drive.status_change import (
    change_text,
    change_time,
    change_to_dict,
)
from tests.unit.terrarium.drive.test_drive_policy import make_record

USER = ActorRef("user", "alice")
LEAD = ActorRef("creature", "lead_1")
# 10:32 UTC, written in another time zone
AT = datetime(2026, 12, 23, 12, 32, tzinfo=timezone(timedelta(hours=2)))


@pytest.mark.parametrize(
    ("before", "after", "by", "reason", "text"),
    [
        (S.DRAFT, S.ACTIVE, USER, None, "Started by the user"),
        (S.PAUSED, S.ACTIVE, LEAD, None, "Resumed by lead"),
        (S.BLOCKED, S.ACTIVE, USER, None, "Resumed by the user"),
        (S.CANCELLED, S.ACTIVE, LEAD, None, "Started again by lead"),
        (S.ACTIVE, S.PAUSED, USER, None, "Paused by the user"),
        (S.ACTIVE, S.CANCELLED, USER, None, "Cancelled by the user"),
        (S.ACTIVE, S.BLOCKED, SYSTEM_ACTOR, "budget", "Blocked by KT"),
        (
            S.ACTIVE,
            S.PAUSED,
            SYSTEM_ACTOR,
            USER_INTERRUPTED_REASON,
            "Paused: the user interrupted its turn",
        ),
    ],
)
def test_the_change_says_what_happened_and_who_did_it(before, after, by, reason, text):
    record = with_status(make_record(status=before), after, by=by, at=AT, reason=reason)
    change = change_to_dict(record)
    assert change["by"] == by.format()
    assert change_text(change, {"lead_1": "lead"}) == text
    assert change_time(change) == "2026-12-23 10:32 UTC"


def test_a_record_that_keeps_its_status_keeps_its_change():
    record = with_status(
        make_record(status=S.ACTIVE), S.PAUSED, by=USER, at=AT, reason=None
    )
    later = AT + timedelta(hours=1)
    same = with_status(record, S.PAUSED, by=LEAD, at=later, reason="more")
    assert same.status_change == record.status_change
    assert same.status_reason == "more"


def test_an_old_record_says_nothing():
    assert change_to_dict(make_record()) is None
    assert change_text(None) == ""
