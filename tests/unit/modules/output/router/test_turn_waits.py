"""How much of a turn was spent waiting for a model's service."""

from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.modules.output.router import turn

START = datetime(2031, 5, 6, 12, tzinfo=timezone.utc)
WAITS, ANSWERS = {"try": 1}, None


@pytest.mark.parametrize(
    ("story", "waited"),
    [
        ([(0, "start"), (10, WAITS), (40, ANSWERS), (50, "end")], 30),
        ([(0, "start"), (10, WAITS), (20, WAITS), (40, ANSWERS)], 30),
        ([(0, "start"), (10, WAITS), (40, "end")], 30),
        ([(0, "start"), (10, WAITS), (40, "end"), (90, ANSWERS)], 30),
        ([(0, WAITS), (60, "start"), (80, ANSWERS), (90, "end")], 20),
        ([(0, "start"), (5, WAITS), (9, "end"), (60, "start"), (70, ANSWERS)], 10),
        ([(0, "start"), (5, WAITS), (9, ANSWERS), (10, "end"), (20, "start")], 0),
    ],
)
async def test_only_the_wait_inside_the_turn_counts(monkeypatch, story, waited):
    observer = turn.TurnObserver()
    for second, what in story:
        now = (START + timedelta(seconds=second)).isoformat()
        monkeypatch.setattr(turn, "utc_now", lambda now=now: now)
        if what == "start":
            await observer.on_processing_start()
        elif what == "end":
            await observer.on_processing_end()
        else:
            told = {"outage": what}
            observer.on_activity_with_metadata(turn.OUTAGE_ACTIVITY, "", told)
    assert observer.waited_s == waited
