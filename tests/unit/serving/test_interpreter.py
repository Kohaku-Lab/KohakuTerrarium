"""Unit tests for :mod:`kohakuterrarium.serving.interpreter`."""

import gc
import subprocess
import sys

import pytest

from kohakuterrarium.serving import interpreter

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


def _applied():
    interpreter.tune_server_interpreter()
    return round(sys.getswitchinterval() * 1000, 3), gc.get_threshold()


class TestTuneServerInterpreter:
    def test_defaults(self):
        assert _applied() == (0.1, (50_000, 20, 10))

    def test_configured_values(self, monkeypatch):
        monkeypatch.setenv("KT_SWITCH_INTERVAL_MS", "2.5")
        monkeypatch.setenv("KT_GC_THRESHOLDS", "9000, 5,7")
        assert _applied() == (2.5, (9000, 5, 7))

    def test_python_keeps_what_the_process_started_with(self, monkeypatch):
        monkeypatch.setenv("KT_SWITCH_INTERVAL_MS", "python")
        monkeypatch.setenv("KT_GC_THRESHOLDS", "Python")
        assert _applied() == (PYTHON[0] * 1000, PYTHON[1])

    @pytest.mark.parametrize("interval", ["fast", "0", "-1", "5000", "nan"])
    @pytest.mark.parametrize("thresholds", ["1,2", "a,b,c", "1,2,3,4", "-1,2,3"])
    def test_invalid_values_fall_back_to_the_defaults(
        self, monkeypatch, interval, thresholds
    ):
        monkeypatch.setenv("KT_SWITCH_INTERVAL_MS", interval)
        monkeypatch.setenv("KT_GC_THRESHOLDS", thresholds)
        assert _applied() == (0.1, (50_000, 20, 10))

    def test_importing_the_library_changes_nothing(self):
        script = (
            "import gc, sys; before = sys.getswitchinterval(), gc.get_threshold()\n"
            "import kohakuterrarium, kohakuterrarium.api.app\n"
            "import kohakuterrarium.serving.web, kohakuterrarium.cli.lab_client\n"
            "assert before == (sys.getswitchinterval(), gc.get_threshold())"
        )
        subprocess.run([sys.executable, "-c", script], check=True, timeout=120)
