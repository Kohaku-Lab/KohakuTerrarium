"""How often a file that cannot be read is asked for again."""

import math

import pytest

from kohakuterrarium.utils.timing import found_at
from kohakuterrarium.utils.timing.found_at import reading, refused

BEAT = 4


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(found_at, "moment", lambda: now[0])
    return now


def _asked_during(seconds, clock, *files):
    """The seconds at which a list that lacks ``files`` is read, by its beats."""
    began, again_at, asked = clock[0], -math.inf, []
    while clock[0] < began + seconds:
        if clock[0] >= again_at:
            asked.append(clock[0] - began)
            with reading() as this:
                for file in files:
                    refused(file)
            again_at = this.again_at
        clock[0] += BEAT
    return asked


def test_a_file_that_stays_refused_is_asked_for_ever_more_seldom(tmp_path, clock):
    file = tmp_path / "a.json"
    file.write_text("one", "utf-8")
    assert _asked_during(28, clock, file) == list(range(0, 28, BEAT))
    assert _asked_during(600, clock, file)[-3:] == [128, 256, 512]
    assert _asked_during(600, clock, file) == [0]

    # Another state of it, and another file beside it, begin anew.
    file.write_text("other", "utf-8")
    assert _asked_during(28, clock, file) == list(range(0, 28, BEAT))
    _asked_during(600, clock, file)
    assert _asked_during(28, clock, file, tmp_path / "b.json") == [*range(0, 28, BEAT)]


def test_a_file_that_was_free_for_long_is_asked_for_often_again(tmp_path, clock):
    file = tmp_path / "a.json"
    file.write_text("one", "utf-8")
    _asked_during(20, clock, file)
    clock[0] += 300
    assert _asked_during(28, clock, file) == list(range(0, 28, BEAT))
