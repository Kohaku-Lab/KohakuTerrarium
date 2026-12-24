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


def test_a_result_rings_at_once_but_not_at_night(tmp_path):
    results = Results(tmp_path / "r.json")
    assert results.add("a", now=at(12), settings=SETTINGS)["ring_at"] == at(12)
    assert results.add("b", now=at(23), settings=SETTINGS)["ring_at"] == at(32)
    assert results.add("c", now=at(26), settings=SETTINGS)["ring_at"] == at(32)


def test_results_nobody_opens_wait_for_the_evening(tmp_path):
    results = Results(tmp_path / "r.json")
    ids = [results.add("x", now=at(10), settings=SETTINGS)["id"] for _ in range(3)]
    assert ids == ["r1", "r2", "r3"]
    assert results.add("y", now=at(11), settings=SETTINGS)["ring_at"] == at(21)
    results.opened("r4", now=at(12))
    assert results.add("z", now=at(13), settings=SETTINGS)["ring_at"] == at(13)


def test_what_the_user_asked_for_waits_for_no_evening(tmp_path):
    results = Results(tmp_path / "r.json")
    for _ in range(3):
        results.add("x", now=at(10), settings=SETTINGS)
    asked = results.add("y", now=at(11), settings=SETTINGS, awaited=True)
    assert asked["ring_at"] == at(11)
    late = results.add("z", now=at(23), settings=SETTINGS, awaited=True)
    assert late["ring_at"] == at(32), "the night stays quiet"


def test_a_result_rings_from_its_time_until_it_is_opened(tmp_path):
    results = Results(tmp_path / "r.json")
    results.add("a", now=at(12), settings=SETTINGS)
    results.add("b", now=at(23), settings=SETTINGS)
    assert [r["id"] for r in results.ringing(at(23.5))] == ["r1"]
    assert [r["id"] for r in results.ringing(at(32))] == ["r2", "r1"]
    results.opened("r2", now=at(33))
    assert [r["id"] for r in results.ringing(at(33))] == ["r1"]


def test_opened_keeps_the_first_time_and_is_stored(tmp_path):
    results = Results(tmp_path / "r.json")
    results.add("x", now=at(10), settings=SETTINGS)
    results.opened("r1", now=at(11))
    results.opened("r1", now=at(12))
    assert Results(tmp_path / "r.json").newest(1)[0]["opened"] == at(11)
    with pytest.raises(NotFoundError):
        results.opened("r2", now=0)
