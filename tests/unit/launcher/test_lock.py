"""The update lock: one holder at a time, on the same file."""

import pytest

from kohakuterrarium.launcher._lock import LockBusy, UpdateLock


def test_a_second_holder_is_refused_until_the_first_lets_go(tmp_path):
    path = tmp_path / ".update.lock"
    path.write_bytes(b"left by an earlier holder" * 10)
    with UpdateLock(path):
        with pytest.raises(LockBusy):
            UpdateLock(path).__enter__()
    # A deleted file could be locked twice, by who opened it before and after.
    assert path.exists()
    with UpdateLock(path):
        pass
