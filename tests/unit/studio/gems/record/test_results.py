"""``studio/gems/record/results.py``."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.gems.record.results import Results
from kohakuterrarium.studio.gems.record.settings import GemSettings

DAY = datetime(2027, 1, 4, tzinfo=timezone.utc).timestamp()
SETTINGS = GemSettings(timezone="UTC")


def at(hour: float) -> float:
    return DAY + hour * 3600


@pytest.fixture
def results(tmp_path):
    return Results(tmp_path / "r.json")


@pytest.mark.parametrize(
    ("unopened", "awaited", "hour", "rings"),
    [
        (0, False, 12, 12),
        (0, False, 23, 32),
        (0, False, 26, 32),
        (3, False, 11, 21),  # nobody opens them: the evening is early enough
        (3, True, 11, 11),  # the user asked for this one
        (3, True, 23, 32),
    ],
)
def test_when_a_result_may_ring(results, unopened, awaited, hour, rings):
    for _ in range(unopened):
        results.add("before", now=at(10), settings=SETTINGS)
    said = results.add("x", now=at(hour), settings=SETTINGS, awaited=awaited)
    assert said["ring_at"] == at(rings)


def test_a_result_rings_from_its_time_until_it_is_opened(results, tmp_path):
    for hour in (10, 11, 12, 23):
        results.add("x", now=at(hour), settings=SETTINGS)
    assert [r["id"] for r in results.ringing(at(23.5))] == ["r3", "r2", "r1"]
    results.opened("r3", now=at(33))
    results.opened("r3", now=at(34))
    assert [r["id"] for r in results.ringing(at(33))] == ["r2", "r1"]
    # The user looks at them, so the next one need not wait for the evening.
    assert results.add("x", now=at(35), settings=SETTINGS)["ring_at"] == at(35)
    assert Results(tmp_path / "r.json").newest(3)[2]["opened"] == at(33)
    with pytest.raises(NotFoundError):
        results.opened("r9", now=0)
