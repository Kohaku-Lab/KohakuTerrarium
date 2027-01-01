"""A lock file that one holder has at a time."""

import os
import threading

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
            assert not second.held and second.is_kept()
        first.release()
        assert not first.held and path.exists()
        with second:
            assert second.held
    # Who writes for a moment does not have the session open.
    with FileLock(path, brief=True):
        assert second.is_taken() and not second.is_kept()
        # Who has just taken it says so a moment later.
        with open(path, "r+b", buffering=0) as file:
            file.seek(1)
            note = file.read()
            file.truncate(1)
            later = threading.Timer(0.05, file.write, (note,))
            file.seek(1)
            later.start()
            assert not second.is_kept()
            later.join()
        assert not second.is_kept()
    # Nor is the next one taken for somebody who had it.
    with second:
        pass
    assert second.read_holder_pid() is None


def test_a_look_at_it_does_not_keep_it_from_who_takes_it(tmp_path):
    """Fault: the list of sessions looked, and a resume was told that it is open."""
    fcntl = pytest.importorskip("fcntl", reason="a look there shares nothing")
    path = tmp_path / "x.lock"
    path.touch()
    with open(path, "rb") as looks:
        fcntl.flock(looks.fileno(), fcntl.LOCK_SH)
        over = threading.Timer(0.02, fcntl.flock, (looks.fileno(), fcntl.LOCK_UN))
        over.start()
        with FileLock(path):
            over.join()
            assert FileLock(path).is_taken()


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


@pytest.mark.skipif(os.name == "nt", reason="Windows deletes no file that is open")
def test_who_waited_for_a_deleted_lock_and_who_comes_later_share_one(tmp_path):
    path = tmp_path / "a.lock"
    waited = FileLock(path, keep_open=True)
    with waited:
        pass
    first = FileLock(path)
    first.acquire()
    first.remove()
    assert not path.exists()
    with waited, pytest.raises(FileLockBusy):
        FileLock(path).acquire()
    waited.close()
