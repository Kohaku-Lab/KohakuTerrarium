"""A saved session is changed by one at a time: who writes waits, and nobody enters then."""

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from kohakuterrarium.machines.answers.terrarium import file_mutations as mut
from kohakuterrarium.session.occupancy.gate import (
    REASON_LEGACY_ENROLLED,
    REASON_LEGACY_PENDING,
    ResourceReleaseError,
    try_fast,
)
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    assert_idle,
    plain_file,
    wait_pending,
)

pytestmark = pytest.mark.timeout(30)

SYSTEM_CALLS = {
    "write": (mut, "open"),
    "replace": (os, "replace"),
    "unlink": (os, "unlink"),
}


@pytest.fixture(params=SYSTEM_CALLS)
def change(request, tmp_path, monkeypatch):
    """Changes a file one way.

    ``change.met`` has what somebody who wanted to open ``owner`` met at that moment.
    """
    place, name = SYSTEM_CALLS[request.param]
    really = getattr(place, name, open)
    fresh = plain_file(tmp_path, "fresh.bin", b"new")

    class Change:
        met, owner, path = [], None, None

        def __call__(self, path, owner=None):
            self.path, self.owner = path, owner or path
            match request.param:
                case "write":
                    mut.write_bytes_enrolled(path, b"new")
                case "replace":
                    mut.replace_enrolled(fresh, path)
                case "unlink":
                    mut.unlink_enrolled(path)

        def is_done(self, path):
            if request.param == "unlink":
                return not path.exists()
            return path.read_bytes() == b"new"

    done = Change()
    done.met = []

    def observed(*args, **more):
        if done.path in args:
            done.met.append(try_fast(done.owner, eligible=True).reason)
        return really(*args, **more)

    monkeypatch.setattr(place, name, observed, raising=False)
    return done


@pytest.mark.parametrize("suffix", ["", "-wal"])
def test_it_waits_for_who_has_the_session_open(tmp_path, change, suffix):
    main = plain_file(tmp_path, data=b"main")
    path = Path(f"{main}{suffix}")
    path.write_bytes(b"old")
    before = main.read_bytes()
    has_it_open = try_fast(main, eligible=True).lease
    with ThreadPoolExecutor(1) as pool:
        changing = pool.submit(change, path, main)
        try:
            wait_pending(main, 1)
            assert change.met == [] and path.read_bytes() == b"old"
            assert try_fast(main, eligible=True).reason == REASON_LEGACY_PENDING
        finally:
            has_it_open.finish(source_released=True)
        changing.result(30)
    assert change.met == [REASON_LEGACY_ENROLLED]
    assert change.is_done(path)
    if suffix:
        assert main.read_bytes() == before
    assert_idle(main)
    assert_idle(path)


def test_a_file_that_may_still_be_open_is_not_touched(tmp_path, change):
    path = plain_file(tmp_path, data=b"old")
    try_fast(path, eligible=True).lease.finish(source_released=False)
    with pytest.raises(ResourceReleaseError):
        change(path)
    assert change.met == [] and path.read_bytes() == b"old"


@pytest.mark.parametrize("name", ["sess.kohakutr.backup", "other.bin"])
def test_other_files_wait_for_nobody(tmp_path, change, name):
    main, other = plain_file(tmp_path, data=b"main"), plain_file(tmp_path, name)
    has_it_open = try_fast(main, eligible=True).lease
    try:
        change(other)
        assert change.is_done(other) and main.read_bytes() == b"main"
    finally:
        has_it_open.finish(source_released=True)
    assert_idle(other)


def test_a_file_that_is_read_for_a_moment_is_waited_for(tmp_path, change):
    path = plain_file(tmp_path, data=b"old")
    with open(path, "rb") as read:
        ends = threading.Timer(0.2, read.close)
        ends.start()
        change(path)
        ends.join()
    assert change.is_done(path)
