"""``llm/plan_windows.py``: no figure that is made up, too old, or of another sign-in."""

import pytest

from kohakuterrarium.llm import plan_windows
from kohakuterrarium.llm.plan_windows import Window, keep, kept, windows_of

NOW = 1_000_000.0


@pytest.fixture
def clock(monkeypatch):
    now = [NOW]
    monkeypatch.setattr(plan_windows.time, "time", lambda: now[0])
    return now


FULL = {"name": "Opus", "used_percent": 104.5, "resets_at": 9, "minutes": 300}
ODD_TIMES = {"used_percent": 0, "resets_at": "soon", "minutes": 0}


@pytest.mark.parametrize(
    "given, found",
    [
        ([FULL, ODD_TIMES], [Window("Opus", 104.5, 9, 300), Window("", 0)]),
        ([{"name": "Opus", "resets_at": 9}, "41%"], []),
        ([{"used_percent": odd} for odd in (None, "41", True, -1, float("nan"))], []),
        (None, []),
        ({"used_percent": 41}, []),
    ],
)
def test_a_window_without_a_figure_is_none(given, found):
    assert windows_of(given) == found


@pytest.mark.parametrize(
    "window, lasts",
    [
        ({"resets_at": NOW + 100, "minutes": 300}, 100),
        ({"minutes": 1}, 60),
        ({}, 1e9),
    ],
)
def test_a_kept_figure_goes_when_its_window_starts_over(clock, window, lasts):
    keep("p", [{"used_percent": 41, **window}])
    clock[0] = NOW + lasts - 1
    assert [one.measured_at for one in kept("p")] == [NOW]
    clock[0] = NOW + lasts
    assert bool(kept("p")) == (lasts == 1e9)


def test_the_figures_are_those_of_the_newest_answer_and_of_one_sign_in(clock):
    long, short = ({"minutes": minutes, "used_percent": 1} for minutes in (10080, 300))
    keep("a/b", [long, short], "ann")
    clock[0] += 5
    keep("a/b", [{**short, "used_percent": 2}], "ann", whole=False)
    found = {
        one.minutes: (one.used_percent, one.measured_at) for one in kept("a/b", "ann")
    }
    assert found == {300: (2, NOW + 5), 10080: (1, NOW)}
    keep("a/b", [], "ann")
    assert len(kept("a/b", "ann")) == 2, "an answer without figures takes none away"
    assert kept("a/b", "bob") == kept("a/b") == kept("a") == []
    keep("a/b", [short], "bob", whole=False)
    assert [one.minutes for one in kept("a/b", "bob")] == [300]
    assert kept("a/b", "ann") == []
