"""A saved session is deleted with every file of it, or stays as it was."""

import shutil
from pathlib import Path

import pytest

from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.drives import migration_lock
from kohakuterrarium.session.occupancy.gate import try_fast
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence import delete_family
from kohakuterrarium.studio.persistence import store as store_mod
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.studio.persistence.store import delete_session_files, disk_usage
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.utils.file.lock import FileLock
from tests.helpers.system.links import link_folder


def _save(folder: Path, name: str = "alice") -> Path:
    folder.mkdir(exist_ok=True)
    path = folder / f"{name}.kohakutr"
    store = SessionStore(str(path), writer_lock=True)
    store.init_meta(name, "agent", "/p", "/w", [name])
    store.append_event(name, "user_input", {"content": "hello"})
    store.close()
    return path


def _contents(folder: Path) -> dict[str, bytes]:
    """What must not get lost; a reader of the database makes an ``-shm`` anew."""
    no_loss = ("lock", "-shm")
    files = (file for file in folder.iterdir() if not file.name.endswith(no_loss))
    return {file.name: file.read_bytes() for file in files}


def _is_free(path: Path) -> bool:
    """Whether a reader that does not wait gets the file."""
    lease = try_fast(path, eligible=True).lease
    if lease is not None:
        lease.finish(source_released=True)
    return lease is not None


@pytest.fixture
def family(tmp_path) -> Path:
    """A session with an older version of itself and everything that lies beside them."""
    path = _save(tmp_path)
    shutil.copyfile(path, f"{path}.v3")
    for version in ("", ".v3"):
        for side in ("-wal", ".drives", ".drives-wal", ".drives-shm"):
            Path(f"{path}{version}{side}").write_bytes(b"rows")
    return path


def test_all_of_it_goes_but_its_locks(tmp_path, family):
    """Drives left behind would belong to the next session of that name."""
    other = _contents(_save(tmp_path / "other").parent)["alice.kohakutr"]
    (tmp_path / "alice-2.kohakutr").write_bytes(other)
    assert delete_session_files("ali", tmp_path) == []
    assert family in delete_session_files("alice", tmp_path)
    assert {file.name for file in tmp_path.glob("alice*")} == {
        "alice-2.kohakutr",
        *(f"alice.kohakutr{v}.lock" for v in ("", ".v3")),
        *(f"alice.kohakutr{v}.drives.migrate-lock" for v in ("", ".v3")),
    }
    assert delete_session_files("alice", tmp_path) == []


@pytest.mark.parametrize(
    "held, error",
    [
        (".lock", SessionLockedError),
        (".v3.lock", SessionLockedError),
        (".v3.drives.migrate-lock", TimeoutError),
    ],
)
def test_who_writes_one_file_of_it_keeps_all(
    tmp_path, family, monkeypatch, tmp_path_factory, held, error
):
    """Also when the folder is reached by another way than the writer went."""
    monkeypatch.setattr(migration_lock, "_MIGRATE_LOCK_TIMEOUT_S", 0)
    before = _contents(tmp_path)
    link_folder(linked := tmp_path_factory.mktemp("beside") / "sessions", tmp_path)
    holder = FileLock(f"{family}{held}")
    holder.acquire()
    try:
        with pytest.raises(error):
            delete_session_files("alice", linked)
    finally:
        holder.release()
    assert _contents(tmp_path) == before and _is_free(family)
    assert delete_session_files("alice", linked)
    assert not family.exists()


@pytest.mark.parametrize("stuck", ["-wal", ".drives", ".v3"])
def test_all_of_it_stays_when_one_file_cannot_be_moved(
    tmp_path, family, monkeypatch, stuck
):
    monkeypatch.setattr(delete_family, "_RENAME_PAUSE_S", 0)
    before, replace = _contents(tmp_path), Path.replace

    def refuse(self, target):
        assert not _is_free(family), "nobody reads it while its files are moved"
        if self.name == f"{family.name}{stuck}":
            raise PermissionError(13, "somebody has it open")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(PermissionError):
        delete_session_files("alice", tmp_path)
    assert _contents(tmp_path) == before and _is_free(family)


def test_a_file_that_is_read_for_two_seconds_is_waited_for(tmp_path, monkeypatch):
    path, waited, replace = _save(tmp_path), [], Path.replace
    monkeypatch.setattr(delete_family.time, "sleep", waited.append)

    def busy(self, target):
        if self == path and sum(waited) < 2:
            raise PermissionError(13, "somebody reads it")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", busy)
    assert delete_session_files("alice", tmp_path) == [path]
    assert not path.exists()


def test_what_cannot_be_removed_no_longer_has_the_name(tmp_path, monkeypatch):
    """Else the next session of that name would open it."""
    path, unlink = _save(tmp_path), Path.unlink
    drives = Path(f"{path}.drives")
    drives.write_bytes(b"rows")
    monkeypatch.setattr(store_mod.time, "sleep", lambda _seconds: None)

    def refuse(self, *args, **kwargs):
        if self.name.startswith(drives.name):
            raise PermissionError(13, "still open")
        return unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", refuse)
    deleted = delete_session_files("alice", tmp_path)
    [left] = [file for file in tmp_path.glob("alice*") if "lock" not in file.name]
    assert left.name.startswith(f"{drives.name}.orphan-") and left in deleted


def test_only_the_session_of_the_folder_that_was_named(tmp_path):
    here, there = _save(tmp_path / "here"), _save(tmp_path / "there")
    index = get_session_index_default(there.parent)
    assert index.names() == {"alice"}
    live_sessions().add(
        there, session_id="alice", session_dir=str(there.parent), boot_id="b"
    )
    assert delete_session_files("alice", there.parent)
    assert not there.exists() and here.exists()
    assert index.names() == set() and live_sessions().get(there) is None
    assert [disk_usage(one.parent)["count"] for one in (here, there)] == [1, 0]
