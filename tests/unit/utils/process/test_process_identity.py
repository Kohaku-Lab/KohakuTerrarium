"""Unit tests for :mod:`kohakuterrarium.utils.process.identity`."""

import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from kohakuterrarium.utils.process import identity as process_identity
from kohakuterrarium.utils.process.identity import (
    Match,
    created_at,
    identity,
    is_running,
    match,
)
from tests.helpers.waiting import wait_until_sync

_SLEEP = [sys.executable, "-c", "import time; time.sleep(120)"]


@pytest.fixture
def child():
    # ``ps`` knows whole seconds only: the child begins in a later one than this process.
    later = created_at(os.getpid()) + timedelta(seconds=1)
    wait_until_sync(lambda: datetime.now(timezone.utc) > later, what="the next second")
    before = datetime.now(timezone.utc)
    process = subprocess.Popen(_SLEEP)
    process.started = before
    yield process
    process.kill()
    process.wait()


def test_a_running_process_keeps_its_identity_until_it_ends(child):
    recorded = identity(child.pid)
    assert recorded and recorded == identity(child.pid)
    assert recorded != identity(os.getpid())
    assert abs(created_at(child.pid) - child.started) < timedelta(seconds=5)
    assert match(child.pid, recorded, None) is Match.SAME
    child.kill()
    child.wait()
    assert match(child.pid, recorded, None) is Match.GONE
    assert not is_running(child.pid) and identity(child.pid) is None


def test_another_process_with_the_recorded_id_is_not_the_recorded_one(child):
    assert match(child.pid, identity(os.getpid()), child.started) is Match.OTHER
    assert Match.OTHER.ended and Match.GONE.ended
    assert not Match.SAME.ended and not Match.UNKNOWN.ended


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(3, Match.SAME), (-30, Match.OTHER), (-86400, Match.OTHER), (600, Match.UNKNOWN)],
)
def test_without_an_identity_the_time_of_the_record_decides(child, seconds, expected):
    recorded_at = created_at(child.pid) + timedelta(seconds=seconds)
    assert match(child.pid, None, recorded_at) is expected
    assert match(child.pid, None, None) is Match.UNKNOWN


def test_a_process_that_cannot_be_read_stays_undecided(monkeypatch):
    monkeypatch.setattr(
        process_identity, "_look", lambda _pid: process_identity._Process()
    )
    now = datetime.now(timezone.utc)
    assert match(5, "windows:1", now) is Match.UNKNOWN
    assert match(5, None, now) is Match.UNKNOWN
    assert is_running(5) and created_at(5) is None


@pytest.mark.parametrize("pid", [0, -1])
def test_no_process_has_an_id_below_one(pid):
    assert match(pid, None, None) is Match.GONE


@pytest.mark.skipif(sys.platform == "win32", reason="zombies are a POSIX state")
def test_a_process_that_only_waits_to_be_reaped_has_ended():
    process = subprocess.Popen([sys.executable, "-c", ""], stdout=subprocess.PIPE)
    process.stdout.read()
    try:
        # Nobody reaps it here, so it stays in the list of processes.
        wait_until_sync(lambda: not is_running(process.pid), what="its end")
        assert process.returncode is None
    finally:
        process.communicate()


@pytest.mark.parametrize(
    ("listed", "expected"),
    [
        ("Ss   Wed Dec 23 04:29:05 2026\n", ("ps:1798000145", 1798000145.0)),
        ("S+   Tue Dec  1 04:29:05 2026\n", ("ps:1796099345", 1796099345.0)),
        ("Z    Wed Dec 23 04:29:05 2026\n", None),
        ("unreadable", (None, None)),
    ],
)
def test_ps_output_is_read_where_there_is_no_proc(monkeypatch, listed, expected):
    asked = {}

    def run(command, **options):
        asked.update(command=command, env=options["env"])
        return SimpleNamespace(stdout=listed)

    monkeypatch.setattr(process_identity.subprocess, "run", run)
    monkeypatch.setattr(process_identity, "_is_taken", lambda _pid: True)
    assert process_identity._look_ps(12) == expected
    assert asked["command"][-1] == "12"
    assert (asked["env"]["LC_ALL"], asked["env"]["TZ"]) == ("C", "UTC")
