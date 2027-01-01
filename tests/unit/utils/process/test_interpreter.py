"""Interpreter resolution for child processes."""

import json
import os
import subprocess
import sys

import pytest

from kohakuterrarium.hosting.at_login.keeper import module_at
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


_TOLD = """
import json, os, runpy, subprocess, sys
import beside, platform
child = [sys.executable, "-c", "import platform; print(platform.WHOSE)"]
of_the_user = subprocess.run(child, capture_output=True, text=True).stdout.strip()
print(json.dumps([__name__, sys.argv[1:], os.getcwd(), beside.WHOSE, of_the_user,
                  hasattr(platform, "WHOSE"), "PYTHONSAFEPATH" in os.environ]))
"""


@pytest.mark.parametrize("is_stub", [False, True], ids=["python", "one without -P"])
def test_a_program_of_kt_has_its_own_modules_only(monkeypatch, tmp_path, is_stub):
    """It works in the folder where it is started, and what it starts finds the files there."""
    here, named = tmp_path / "here", tmp_path / "named"
    for folder in (here, named):
        folder.mkdir()
    for name in ("platform", "runpy", "json", "beside"):
        (here / f"{name}.py").write_text("WHOSE = 'here'\n", "utf-8")
    (named / "beside.py").write_text("WHOSE = 'named'\n", "utf-8")
    (named / "kt_told.py").write_text(_TOLD, "utf-8")
    monkeypatch.setattr(interpreter, "executable_is_stub", lambda: is_stub)
    command = [sys.executable, *interpreter.own_module("kt_told", "a b", "-m", '"c"')]
    ended = subprocess.run(
        command,
        cwd=here,
        env={**os.environ, "PYTHONPATH": str(named)},
        capture_output=True,
        encoding="utf-8",
    )
    assert ended.returncode == 0, ended.stderr
    words = ["a b", "-m", '"c"']
    told = ["__main__", words, str(here), "named", "here", False, False]
    assert json.loads(ended.stdout) == told


@pytest.mark.parametrize(
    "command, place",
    [
        ("py -m kt serve -m -c", 2),
        ("py -P -m kt", 3),
        ("py --flag -c code kt -m x", 4),
        ("py file", 0),
        ("py -c code", 0),
        ("py -m", 0),
    ],
)
def test_where_a_saved_command_names_its_module(command, place):
    assert module_at(command.split()) == place
