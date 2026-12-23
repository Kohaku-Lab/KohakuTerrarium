"""``stay/record.py``: which recorded servers still run."""

import os
import stat
import subprocess
import sys

import pytest

from kohakuterrarium.serving.desktop.stay import record
from kohakuterrarium.utils.process_identity import Match, identity


@pytest.fixture(autouse=True)
def _folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))


def _write(**fields):
    path = record.new_record()
    record.write_record(path, fields)
    return path


def test_only_servers_that_run_are_listed_and_ended_ones_leave_no_record():
    ended = subprocess.Popen([sys.executable, "-c", ""])
    process = identity(ended.pid)
    ended.wait()
    here = os.getpid()
    mine = _write(**record.describe_server(8001), status=record.WAITING)
    gone = _write(pid=ended.pid, process=process or "x", status=record.WAITING)
    # The process id of a server that died now belongs to another program.
    taken = _write(pid=here, process="another program", status=record.WAITING)
    unsure = _write(pid=here, status=record.WAITING)
    broken = record.new_record()
    broken.write_text("{", encoding="utf-8")

    assert [path for path, _ in record.server_records()] == [mine]
    assert not gone.exists() and not taken.exists()
    assert unsure.exists() and broken.exists()
    assert record.find_server(record.read_record(unsure)) is Match.UNKNOWN


@pytest.mark.skipif(os.name != "posix", reason="Windows files follow the profile")
def test_other_users_cannot_read_a_record():
    path = _write(status=record.READY, token="secret")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_the_running_code_names_the_place_it_lies_in():
    assert record.running_code().endswith("kohakuterrarium")
