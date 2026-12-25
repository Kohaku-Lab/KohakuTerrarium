"""Unit tests for ``utils/file/lock.py`` — cross-process advisory lock.

Behavior-first: assert that a second acquire on the same path is refused
while the first is held (even within this process — a different open file
description conflicts), that release frees it for re-acquisition, that the
holder pid is recorded + surfaced, idempotent release, and the context
manager form.
"""

import os
import sys
import threading

import pytest

from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy


class TestAcquireRelease:
    def test_second_acquire_is_refused(self, tmp_path):
        lp = tmp_path / "x.lock"
        a = FileLock(lp)
        a.acquire()
        try:
            b = FileLock(lp)
            with pytest.raises(FileLockBusy) as exc:
                b.acquire()
            # The holder pid is recorded in the lock file and surfaced.
            assert exc.value.holder_pid == os.getpid()
            assert b.held is False
        finally:
            a.release()

    def test_release_frees_for_reacquire(self, tmp_path):
        lp = tmp_path / "x.lock"
        a = FileLock(lp)
        a.acquire()
        a.release()
        assert a.held is False
        # A fresh lock can now take it.
        b = FileLock(lp)
        b.acquire()
        assert b.held is True
        b.release()

    def test_release_is_idempotent(self, tmp_path):
        a = FileLock(tmp_path / "x.lock")
        a.acquire()
        a.release()
        a.release()  # no raise
        assert a.held is False

    def test_double_acquire_same_object_is_noop(self, tmp_path):
        a = FileLock(tmp_path / "x.lock")
        a.acquire()
        a.acquire()  # already held — no raise, still held
        assert a.held is True
        a.release()

    def test_lockfile_persists_after_release(self, tmp_path):
        # The sidecar file is intentionally NOT unlinked on release
        # (unlinking races -> split-brain). It stays and is reacquirable.
        lp = tmp_path / "x.lock"
        a = FileLock(lp)
        a.acquire()
        a.release()
        assert lp.exists()
        b = FileLock(lp)
        b.acquire()  # still acquirable on the leftover file
        b.release()


class TestKeepOpen:
    def test_the_lock_is_free_between_uses_and_the_file_after_close(self, tmp_path):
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

    @pytest.mark.skipif(sys.platform == "win32", reason="a look there shares nothing")
    def test_a_look_at_it_does_not_keep_it_from_who_takes_it(self, tmp_path):
        """Fault: the list of sessions looked, and a resume was told that it is open."""
        import fcntl

        path = tmp_path / "x.lock"
        path.touch()
        with open(path, "rb") as looks:
            fcntl.flock(looks.fileno(), fcntl.LOCK_SH)
            over = threading.Timer(0.02, fcntl.flock, (looks.fileno(), fcntl.LOCK_UN))
            over.start()
            lock = FileLock(path)
            lock.acquire()
            over.join()
            assert FileLock(path).is_taken()
            lock.release()


class TestContextManager:
    def test_with_block_acquires_and_releases(self, tmp_path):
        lp = tmp_path / "x.lock"
        with FileLock(lp) as held:
            assert held.held is True
            other = FileLock(lp)
            with pytest.raises(FileLockBusy):
                other.acquire()
        # released on exit -> acquirable again
        post = FileLock(lp)
        post.acquire()
        post.release()


class TestHolderPid:
    def test_read_holder_pid_after_acquire(self, tmp_path):
        a = FileLock(tmp_path / "x.lock")
        a.acquire()
        try:
            assert a.read_holder_pid() == os.getpid()
        finally:
            a.release()

    def test_read_holder_pid_missing_file(self, tmp_path):
        assert FileLock(tmp_path / "nope.lock").read_holder_pid() is None
