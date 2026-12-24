"""Many who ask for a fresh list at once are answered by few looks at the folder."""

import threading
from types import SimpleNamespace

import pytest

from kohakuterrarium.studio.persistence.session_index import refresh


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
    tmp_path, monkeypatch, looks, whole, expected
):
    """Not with one that failed, and who wants every file read gets that."""
    arrived, begun = threading.Semaphore(0), threading.Semaphore(0)
    go_on, seen = threading.Event(), []

    class Lock:
        """Tells when somebody has asked and waits for its turn."""

        def __init__(self):
            self._lock = threading.Lock()

        def __enter__(self):
            arrived.release()
            self._lock.acquire()

        def __exit__(self, *_error):
            self._lock.release()

    def look(_index, _folder, *, full=False, running=()):
        seen.append(full)
        begun.release()
        assert go_on.wait(5)
        if looks == "raise":
            raise RuntimeError("the disk is away")
        return SimpleNamespace(went_on=[], aborted=looks == "find no folder")

    monkeypatch.setattr(refresh, "threading", SimpleNamespace(Lock=Lock))
    monkeypatch.setattr(refresh, "reconcile", look)

    def ask(full):
        try:
            refresh.reconcile_guarded(tmp_path, None, full_rescan=full)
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
