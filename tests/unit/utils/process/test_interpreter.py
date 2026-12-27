"""Interpreter resolution for child processes."""

import sys

import pytest

from kohakuterrarium.launcher.interpreter_mode import FLAG, STUB_ENV
from kohakuterrarium.utils.process import interpreter


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in (interpreter.PYTHON_ENV, STUB_ENV, "KT_LAUNCHER_EXEC"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(
    "environment, stub, bundled, command",
    [
        ({}, False, False, ["{here}"]),
        ({STUB_ENV: "{here}"}, True, True, ["{here}", FLAG]),
        ({STUB_ENV: "{here}.other"}, False, False, ["{here}"]),
        ({"KT_LAUNCHER_EXEC": "1"}, False, True, ["{here}"]),
        ({STUB_ENV: "{here}", interpreter.PYTHON_ENV: "/py"}, True, True, ["/py"]),
    ],
    ids=["python", "stub", "stub of another", "launcher", "named"],
)
def test_what_runs_a_child_process(monkeypatch, environment, stub, bundled, command):
    for name, value in environment.items():
        monkeypatch.setenv(name, value.format(here=sys.executable))
    assert interpreter.executable_is_stub() is stub
    assert interpreter.is_briefcase_runtime() is bundled
    wanted = [part.format(here=sys.executable) for part in command]
    assert interpreter.python_command() == wanted


def test_a_path_file_beside_the_executable_marks_a_stub(monkeypatch, tmp_path):
    exe = tmp_path / "App.exe"
    exe.touch()
    (tmp_path / "python313._pth").touch()
    monkeypatch.setattr(sys, "executable", str(exe))
    assert interpreter.python_command() == [str(exe), FLAG]
