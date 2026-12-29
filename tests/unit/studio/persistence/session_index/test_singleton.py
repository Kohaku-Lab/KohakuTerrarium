"""The one index that a process has of a session folder, from its first look on."""

import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import session_index as pkg
from kohakuterrarium.studio.persistence.session_index import reconcile as reconcile_mod
from kohakuterrarium.studio.persistence.session_index import (
    ReconcileReport,
    close_session_index,
    get_session_index_default,
    open_session_index,
)


@pytest.fixture(autouse=True)
def _closed_index():
    yield
    close_session_index()


def _make_session(session_dir: Path, name: str) -> Path:
    path = session_dir / f"{name}.kohakutr"
    with closing(SessionStore(str(path))) as store:
        store.init_meta(f"sid-{name}", "agent", "/p.yaml", "/w", [name])
    return path


def test_a_session_that_is_just_being_opened_is_listed(tmp_path, monkeypatch):
    """The first look comes while the store of one of two sessions opens."""
    for name in ("alice", "bob"):
        _make_session(tmp_path, name)
    opening, real = ["alice.kohakutr"], reconcile_mod.SessionReadView

    def view(path):
        if Path(path).name in opening:
            opening.clear()
            raise SessionNotReadyError(str(path))
        return real(path)

    monkeypatch.setattr(reconcile_mod, "SessionReadView", view)
    listed = get_session_index_default(tmp_path).matching()
    assert sorted((row["filename"], row["damage"]) for row in listed) == [
        ("alice.kohakutr", ""),
        ("bob.kohakutr", ""),
    ]


def test_all_who_come_at_the_same_time_get_the_same_one(tmp_path):
    """A second one would never be closed, and both would write the same rows."""
    together = threading.Barrier(8)

    def opened(_number):
        together.wait(30)
        return open_session_index(tmp_path)

    with ThreadPoolExecutor(8) as pool:
        assert len({id(index) for index in pool.map(opened, range(8))}) == 1


@pytest.mark.parametrize("fault", ["raises", "aborted"])
def test_a_first_look_that_failed_is_made_again(tmp_path, monkeypatch, fault):
    """Else the list stays empty until the next start."""
    _make_session(tmp_path, "alice")

    def failed(*_args, **_kwargs):
        if fault == "raises":
            raise OSError("temporary directory failure")
        return ReconcileReport(read=0, deleted=0, total=0, elapsed_ms=0, aborted=True)

    with monkeypatch.context() as away:
        away.setattr(pkg, "_run_reconcile", failed)
        assert get_session_index_default(tmp_path).count() == 0
    assert get_session_index_default(tmp_path).names() == {"alice"}


def test_a_restart_finds_what_came_and_went_meanwhile(tmp_path):
    path = _make_session(tmp_path, "alice")
    assert get_session_index_default(tmp_path).names() == {"alice"}
    close_session_index()
    path.unlink()
    for beside in tmp_path.glob("alice.kohakutr-*"):
        beside.unlink()
    _make_session(tmp_path, "bob")
    assert get_session_index_default(tmp_path).names() == {"bob"}


def test_a_list_does_not_wait_for_a_look_that_somebody_asked_for(tmp_path, monkeypatch):
    _make_session(tmp_path, "alice")
    index = get_session_index_default(tmp_path)
    reads, go_on, read = threading.Event(), threading.Event(), pkg.read_entry_from_disk

    def paused(path, known=None):
        reads.set()
        assert go_on.wait(30)
        return read(path, known)

    monkeypatch.setattr(reconcile_mod, "read_entry_from_disk", paused)
    with ThreadPoolExecutor(max_workers=2) as pool:
        scan = pool.submit(reconcile_mod.reconcile, index, tmp_path, full=True)
        try:
            assert reads.wait(30)
            listed = pool.submit(get_session_index_default, tmp_path)
            assert listed.result(timeout=30) is index and not scan.done()
        finally:
            go_on.set()
