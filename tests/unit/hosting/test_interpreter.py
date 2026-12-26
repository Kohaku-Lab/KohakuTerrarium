"""Unit tests for :mod:`kohakuterrarium.hosting.interpreter`."""

import gc
import sys

import pytest

from kohakuterrarium.hosting import interpreter

PYTHON = (0.005, (700, 10, 10))


@pytest.fixture(autouse=True)
def restored(monkeypatch):
    """Start from known values and hand the test process its own back."""
    before = sys.getswitchinterval(), gc.get_threshold()
    monkeypatch.delenv(interpreter.SWITCH_INTERVAL_ENV, raising=False)
    monkeypatch.delenv(interpreter.GC_THRESHOLDS_ENV, raising=False)
    sys.setswitchinterval(PYTHON[0])
    gc.set_threshold(*PYTHON[1])
    yield
    sys.setswitchinterval(before[0])
    gc.set_threshold(*before[1])


DEFAULTS = (0.1, (50_000, 20, 10))


@pytest.mark.parametrize(
    ("interval", "thresholds", "applied"),
    [
        ("", "", DEFAULTS),
        ("2.5", "9000, 5,7", (2.5, (9000, 5, 7))),
        # Python keeps what the process started with
        ("python", "Python", (PYTHON[0] * 1000, PYTHON[1])),
        # what cannot be used counts as nothing
        ("fast", "1,2", DEFAULTS),
        ("0", "a,b,c", DEFAULTS),
        ("-1", "1,2,3,4", DEFAULTS),
        ("5000", "-1,2,3", DEFAULTS),
        ("nan", "", DEFAULTS),
    ],
)
def test_the_interpreter_of_a_server(monkeypatch, interval, thresholds, applied):
    if interval:
        monkeypatch.setenv("KT_SWITCH_INTERVAL_MS", interval)
    if thresholds:
        monkeypatch.setenv("KT_GC_THRESHOLDS", thresholds)
    interpreter.tune_server_interpreter()
    assert (round(sys.getswitchinterval() * 1000, 3), gc.get_threshold()) == applied
