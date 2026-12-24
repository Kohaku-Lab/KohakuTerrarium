"""``kt_look`` at 'log': what went wrong in KT, for a manager."""

import os
import time

import pytest

from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.know.log import log
from kohakuterrarium.studio.manage.know.settings.entry import Here
from kohakuterrarium.utils.logging import log_dir

KEY = "sk-proj-" + "a1B2c3D4" * 6
LINES = f"""\
[09:00:00] [kohakuterrarium.api] [INFO] Server started
[09:00:01] [kohakuterrarium.llm] [ERROR] Request 1 failed with {KEY}
Traceback (most recent call last):
  File "x.py", line 1, in go
TimeoutError: no answer
[09:00:02] [kohakuterrarium.packages] [WARNING] Two packages have one name
[09:00:03] [kohakuterrarium.llm] [ERROR] Request 2 failed with {KEY}
Traceback (most recent call last):
TimeoutError: no answer
"""


def _write(name: str, text: str, days_ago: int = 0) -> None:
    log_dir().mkdir(parents=True, exist_ok=True)
    path = log_dir() / f"2026-12-24_090000_pid{name}_0123abcd.log"
    path.write_text(text, "utf-8")
    at = time.time() - days_ago * 86400
    os.utime(path, (at, at))


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "kt"))
    return Here(None, Reach(session_dir=tmp_path))


def test_trouble_is_told_once_the_newest_last_and_without_keys(here):
    _write("1", LINES)
    _write("2", LINES.replace("Two packages", "Long ago two packages"), days_ago=30)
    told = log(here).splitlines()
    assert len([line for line in told if line.startswith("[")]) == 2
    assert "Two packages have one name" in told[1]
    assert "Request 2 failed" in told[2] and told[2].endswith("(2 times)")
    assert "TimeoutError: no answer" in told[2]
    assert KEY not in "\n".join(told)
    assert "started" in log(here, "server start")
    assert "none in the last" in log(here, "zebra")


def test_nothing_there_and_somebody_who_does_not_run_it(here, tmp_path):
    assert "none in the last" in log(here)
    _write("1", LINES)
    other = Reach(session_dir=tmp_path, user_id=7, server=lambda: {"runs_host": False})
    assert "Request" not in log(Here(None, other))
