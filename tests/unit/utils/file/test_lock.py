"""A lock file that one holder has at a time."""

import os

import pytest

from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy


def test_one_holder_at_a_time_who_can_be_named(tmp_path):
    path = tmp_path / "x.lock"
    first, second = FileLock(path), FileLock(path)
    assert first.read_holder_pid() is None
    for _ in range(2):  # the file stays there and can be locked again
        with first as held:
            first.acquire()
            assert held.held and first.read_holder_pid() == os.getpid()
            with pytest.raises(FileLockBusy) as refused:
                second.acquire()
            assert refused.value.holder_pid == os.getpid()
            assert not second.held
        first.release()
        assert not first.held and path.exists()
        with second:
            assert second.held


def test_a_lock_that_keeps_its_file_open_is_free_between_uses(tmp_path):
    path = tmp_path / "s.lock"
    kept, other = FileLock(path, keep_open=True), FileLock(path)
    for _ in range(2):
        with kept:
            with pytest.raises(FileLockBusy):
                other.acquire()
        with other:
            with pytest.raises(FileLockBusy):
                kept.acquire()
            assert not kept.held
    kept.acquire()
    kept.close()
    assert not kept.held
    with other:
        pass
    path.unlink()
