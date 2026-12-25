"""Many who ask for a fresh list at once are answered by few looks at the folder."""

import math
import os
import threading
import time
from types import SimpleNamespace

import pytest

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import reconcile, refresh
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.timing.found_at import reading


@pytest.fixture
def arrived(monkeypatch):
    """Counts who has asked and waits for its turn."""
    arrived = threading.Semaphore(0)

    class Lock:
        def __init__(self):
            self._lock = threading.Lock()

        def __enter__(self):
            arrived.release()
            self._lock.acquire()

        def __exit__(self, *_error):
            self._lock.release()

    monkeypatch.setattr(refresh, "threading", SimpleNamespace(Lock=Lock))
    return arrived


@pytest.mark.parametrize(
    "looks, whole, expected",
    [
        ("work", False, 2),
        ("work", True, 3),
        ("find no folder", False, 3),
        ("raise", False, 3),
    ],
)
def test_who_waits_is_content_with_a_look_begun_after_it_asked(
    tmp_path, monkeypatch, arrived, looks, whole, expected
):
    """Not with one that failed, and who wants every file read gets that."""
    begun, go_on, seen = threading.Semaphore(0), threading.Event(), []

    def look(_index, _folder, *, full=False, running=(), scan=None):
        seen.append(full)
        begun.release()
        assert go_on.wait(5)
        if looks == "raise":
            raise RuntimeError("the disk is away")
        failed = looks == "find no folder"
        return SimpleNamespace(went_on=[], unread=[], aborted=failed, scan=None)

    monkeypatch.setattr(refresh, "reconcile", look)

    index = SimpleNamespace(reads_behind=False)

    def ask(full):
        try:
            refresh.reconcile_guarded(tmp_path, index, full_rescan=full)
        except RuntimeError:
            assert looks == "raise"

    first = threading.Thread(target=ask, args=(False,))
    first.start()
    assert begun.acquire(timeout=5)
    others = [threading.Thread(target=ask, args=(whole,)) for _ in range(2)]
    for other in others:
        other.start()
    for _ in range(3):
        assert arrived.acquire(timeout=5)
    assert len(seen) == 1
    go_on.set()
    for thread in (first, *others):
        thread.join(5)
    assert seen == [False] + [whole] * (expected - 1)
    # Nobody looks now: who asks gets a look of its own.
    ask(False)
    assert len(seen) == expected + 1


def test_who_waits_takes_over_a_scan_and_keeps_what_came_after_it(
    tmp_path, monkeypatch, arrived
):
    """A session that is indexed after the scan is not one that was deleted."""
    index = SessionIndex(tmp_path / ".kt-index.kvault")
    begun, go_on, scans = threading.Event(), threading.Event(), []
    scan = reconcile.session_file_groups

    def make(name):
        store = SessionStore(tmp_path / f"{name}.kohakutr")
        store.init_meta(name, "agent", "", str(tmp_path), ["ann"])
        store.close()
        return tmp_path / f"{name}.kohakutr"

    def watched(folder):
        scans.append(folder)
        found = scan(folder)
        if len(scans) == 1:
            begun.set()
            assert go_on.wait(5)
        else:
            index.upsert(reconcile.read_entry_from_disk(make("late")))
        return found

    make("first")
    monkeypatch.setattr(reconcile, "session_file_groups", watched)

    def ask():
        refresh.reconcile_guarded(
            tmp_path, index, full_rescan=False, running={"another"}
        )

    try:
        threads = [threading.Thread(target=ask) for _ in range(4)]
        threads[0].start()
        assert begun.wait(5)
        make("second")
        for thread in threads[1:]:
            thread.start()
        for _ in threads:
            assert arrived.acquire(timeout=5)
        go_on.set()
        for thread in threads:
            thread.join(5)
        assert index.names() == {"first", "second", "late"}
        assert len(scans) == 2
    finally:
        index.close()


def test_a_session_that_another_program_holds_is_told_as_not_judged_yet(
    tmp_path, monkeypatch
):
    """Its file says nothing new once it is free, so who follows the list looks again."""
    file = tmp_path / "held.kohakutr"
    store = SessionStore(file)
    store.init_meta("held", "agent", "", str(tmp_path), ["alice"])
    store.close()
    os.utime(file, (time.time() - 3600,) * 2)
    index, view, held = SessionIndex(tmp_path / "index.kvault"), SessionReadView, True

    def open_if_free(path):
        if held:
            raise PermissionError(13, "another program has it", str(path))
        return view(path)

    monkeypatch.setattr(reconcile, "SessionReadView", open_if_free)
    try:
        seen, passes = [], []
        for held in (True, True, True, False):
            with reading() as this:
                refresh.reconcile_guarded(tmp_path, index, full_rescan=False)
            seen.append((this.again_at < math.inf, index.count()))
            passes.append(index.meta_get("last_reconcile_at"))
        assert seen == [(True, 0)] * 3 + [(False, 1)]
        # What finds nothing new writes nothing: a write is news for the lists.
        assert passes[0] == passes[1] == passes[2] != passes[3]
    finally:
        index.close()


def test_a_file_that_may_be_in_the_making_is_told_as_not_judged_yet(tmp_path):
    """Its row comes by the time alone, so who follows the list has to look again."""
    index = SessionIndex(tmp_path / "index.kvault")
    file = tmp_path / "torn.kohakutr"
    file.write_bytes(b"no session")
    try:
        seen = []
        for age in (0, 60):
            os.utime(file, (time.time() - age,) * 2)
            with reading() as this:
                refresh.reconcile_guarded(tmp_path, index, full_rescan=False)
            seen.append((this.again_at < math.inf, index.count()))
        assert seen == [(True, 0), (False, 1)]
    finally:
        index.close()
