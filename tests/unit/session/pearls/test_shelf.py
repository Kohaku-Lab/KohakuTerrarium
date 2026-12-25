"""Unit tests for :mod:`kohakuterrarium.session.pearls.shelf`."""

from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.pearls.shelf import EXCERPT, pearls_of_file
from kohakuterrarium.session.readonly.reader import SessionReader
from kohakuterrarium.session.store import SessionStore


def _keep(store, creature, pearl_id, kind, title, rel, content, turn=1):
    store.write_artifact(rel, content)
    version = new_version(pearl_id, kind, title, rel, media_type="text/plain")
    store.append_event(creature, "pearl_version", version, turn_index=turn)


def _files(folder):
    """Every file with its time and bytes; SQLite's own helper files aside."""
    return {
        path: (path.stat().st_mtime_ns, path.read_bytes())
        for path in folder.rglob("*")
        if path.is_file() and not path.name.endswith(("-wal", "-shm"))
    }


def test_the_newest_version_of_every_creature_is_read_and_nothing_written(
    tmp_path, monkeypatch
):
    path = tmp_path / "s.kohakutr"
    store = SessionStore(path)
    store.init_meta("s", "agent", "", str(tmp_path), ["alice", "bob"])
    long = "珍" * 1000
    _keep(store, "alice", "p1", "doc", "Plan", "pearls/docs/1.md", b"first")
    _keep(store, "alice", "p1", "doc", "Plan B", "pearls/docs/2.md", long.encode(), 2)
    _keep(store, "bob", "p2", "page", "Site", "apps/docs/3.html", b"<p>secret</p>")
    _keep(store, "bob", "p3", "code", "gone.py", "pearls/code/4.txt", b"x")
    (tmp_path / "s.artifacts/pearls/code/4.txt").unlink()

    # While it runs the session answers itself; its file is not opened again.
    with monkeypatch.context() as patched:
        patched.setattr(SessionStore, "open_readonly", None)
        live = pearls_of_file(path)
    store.close()
    with SessionReader(path):
        assert pearls_of_file(path) == live
    before = _files(tmp_path)
    rows = pearls_of_file(path)
    assert live == rows
    assert _files(tmp_path) == before

    plan, site, gone = rows
    assert (plan["creature"], plan["title"], plan["latest"]) == ("alice", "Plan B", 2)
    assert plan["excerpt"] == "珍" * EXCERPT
    assert (site["creature"], site["kind"], site["excerpt"]) == ("bob", "page", "")
    assert (gone["title"], gone["excerpt"]) == ("gone.py", "")


def test_only_the_copy_of_another_machine_is_read_without_artifacts(tmp_path):
    path = tmp_path / "s.kohakutr"
    path.write_bytes(b"not a session")
    assert pearls_of_file(path) == []

    copy = tmp_path / MIRROR_FOLDER / "s.kohakutr"
    copy.parent.mkdir()
    store = SessionStore(copy)
    store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
    version = new_version("p1", "doc", "Plan", "pearls/docs/1.md", media_type="text/x")
    store.append_event("alice", "pearl_version", version, turn_index=1)
    store.close()
    [row] = pearls_of_file(copy)
    assert (row["title"], row["excerpt"]) == ("Plan", "")
