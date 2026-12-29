"""Unit tests for :mod:`kohakuterrarium.session.search.write_lock`."""

import threading

import pytest

from kohakuterrarium.session.search import write_lock
from kohakuterrarium.session.search.write_lock import IndexBusyError, IndexWriteLock


def test_a_second_writer_waits_for_the_first(tmp_path):
    path, order = str(tmp_path / "s.kohakutr"), []
    entered = threading.Event()

    def second():
        entered.set()
        with IndexWriteLock(path):
            order.append("second")

    first = IndexWriteLock(path)
    thread = threading.Thread(target=second)
    with first:
        with first:
            pass
        # Leaving the inner block keeps the lock.
        thread.start()
        entered.wait(30)
        thread.join(0.1)
        order.append("first")
    thread.join(30)
    assert order == ["first", "second"]


def test_a_writer_gives_up_and_can_try_again(tmp_path, monkeypatch):
    monkeypatch.setattr(write_lock, "WRITE_WAIT", 0.05)
    path = str(tmp_path / "s.kohakutr")
    waiting = IndexWriteLock(path)
    with IndexWriteLock(path):
        with pytest.raises(IndexBusyError, match="written elsewhere"):
            waiting.__enter__()
        with IndexWriteLock(str(tmp_path / "other.kohakutr")):
            pass
    with waiting:
        pass


def test_no_file_appears_next_to_the_session(tmp_path):
    with IndexWriteLock(str(tmp_path / "s.kohakutr")):
        assert list(tmp_path.iterdir()) == []
