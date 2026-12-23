"""The process that keeps a worker running from a login on."""

import ast
import json
import os
import sys
from pathlib import Path

import pytest

from kohakuterrarium.serving.at_login import keeper


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "工作 區"
    path.mkdir()
    return path


def _order(folder: Path, code: str, **more) -> None:
    order = {"command": [sys.executable, "-c", code], "env": {}, "without": []}
    (folder / keeper.ORDER).write_text(json.dumps({**order, **more}), encoding="utf-8")


def test_it_waits_longer_after_each_failure_in_a_row(folder):
    _order(folder, "print('here'); raise SystemExit(3)")
    pauses = []

    def sleep(seconds):
        assert (folder / keeper.PID).read_text(encoding="utf-8") == str(os.getpid())
        pauses.append(seconds)
        if len(pauses) == 3:
            (folder / keeper.ORDER).unlink()

    keeper.keep(folder, sleep=sleep)
    assert pauses == [5, 10, 20]
    log = (folder / keeper.LOG).read_text(encoding="utf-8").splitlines()
    assert log[:3] == ["here", "worker ended (3), next start in 5 s", "here"]
    assert not (folder / keeper.PID).exists()


def test_the_pause_has_an_end_and_a_long_run_forgets_the_failures():
    pause, pauses = 0.0, []
    for ran_for in [1, 1, 1, 1, 1, 1, 1, 1, 1, 700, 1]:
        pause = keeper.pause_after(pause, ran_for)
        pauses.append(pause)
    assert pauses == [5, 10, 20, 40, 80, 160, 320, 600, 600, 5, 10]


def test_a_worker_that_was_stopped_stays_stopped(folder):
    _order(folder, "pass")
    keeper.keep(folder, sleep=lambda _s: pytest.fail("it was started again"))
    assert (folder / keeper.LOG).read_text(encoding="utf-8") == ""


def test_a_python_that_is_gone_is_tried_again_with_a_pause(folder):
    _order(folder, "", command=[str(folder / "gone" / "python")])
    seen = []

    def sleep(seconds):
        seen.append(seconds)
        _order(folder, "pass")

    keeper.keep(folder, sleep=sleep)
    assert seen == [5]


def test_the_settings_of_another_worker_do_not_reach_it(folder, monkeypatch):
    monkeypatch.setenv("KT_CLIENT_NAME", "other")
    monkeypatch.setenv("KEPT", "1")
    code = "import os; e = os.environ; print(e.get('KT_CLIENT_NAME'), e['KEPT'], e['A'], os.getcwd() == os.path.expanduser('~'))"
    _order(folder, code, env={"A": "2"}, without=["KT_CLIENT_NAME"])
    keeper.keep(folder)
    assert (folder / keeper.LOG).read_text(encoding="utf-8").strip() == "None 1 2 True"


def test_a_long_log_is_put_aside(folder, monkeypatch):
    monkeypatch.setattr(keeper, "LOG_LIMIT", 3)
    (folder / keeper.LOG).write_text("before", encoding="utf-8")
    _order(folder, "print('now')")
    keeper.keep(folder)
    assert (folder / "worker.old.log").read_text(encoding="utf-8") == "before"
    assert (folder / keeper.LOG).read_text(encoding="utf-8").strip() == "now"


def test_it_needs_nothing_of_kohakuterrarium():
    tree = ast.parse(Path(keeper.__file__).read_text(encoding="utf-8"))
    names = {
        name.split(".")[0]
        for node in ast.walk(tree)
        for name in (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
        )
    }
    assert names <= sys.stdlib_module_names
