"""Tables opened to read leave the files of a session as they are."""

from pathlib import Path

import pytest
from kohakuvault import KVault

import kohakuterrarium.session.vault.library as library
from kohakuterrarium.session.vault.handles import dispose, is_disposed
from kohakuterrarium.session.vault.read import (
    open_read_table,
    open_read_table_or_absent,
    wal_path,
)


@pytest.fixture
def opened():
    """Tables to release in the end."""
    tables = []
    yield tables
    for table in reversed(tables):
        dispose(table)


@pytest.fixture
def write(tmp_path, opened):
    """Open the session file as its writer."""

    def write():
        writer = KVault(str(tmp_path / "s.kohakutr"), table="meta")
        writer.enable_auto_pack()
        opened.append(writer)
        return writer

    return write


@pytest.fixture
def path(tmp_path, write):
    """A closed session file."""
    writer = write()
    writer.put_many([("a", 1), ("b", {"x": 2})])
    writer.close()
    return tmp_path / "s.kohakutr"


@pytest.fixture
def read(path, opened):
    def read(table="meta", **options):
        opened.append(open_read_table_or_absent(path, table, **options))
        return opened[-1]

    return read


def test_a_closed_file_is_read_without_a_trace(path, read):
    def files():
        beside = filter(Path.is_file, path.parent.iterdir())
        return {found.name: found.read_bytes() for found in beside}

    before = files()
    table = read(snapshot=True)
    assert table.get_many(["a", "b"]) == [1, {"x": 2}]
    with pytest.raises(Exception):
        table["c"] = 3
    dispose(table)
    assert files() == before


def test_a_snapshot_of_a_live_file_follows_its_writer(path, write, read):
    writer = write()
    writer["late"] = "row"
    assert wal_path(path).exists()
    table = read(snapshot=True)
    assert table.get("late") == "row"
    writer["later"] = 2
    assert table.get("later") == 2


def test_a_shared_reader_sees_a_writer_that_starts_later(write, read):
    table = read(snapshot=False)
    writer = write()
    writer.put_many([(f"k{i}", i) for i in range(300)])
    writer.checkpoint()
    assert (table.get("k299"), table.get("a")) == (299, 1)
    writer.close()
    assert table.get("k150") == 150


def test_what_is_no_database_is_an_error(tmp_path):
    path = tmp_path / "garbage.kohakutr"
    path.write_bytes(b"not a database at all")
    with pytest.raises(Exception, match="not a database"):
        open_read_table_or_absent(path, "meta", snapshot=True)


def test_a_table_that_cannot_be_set_up_is_released(path, monkeypatch, opened):
    class Failing(KVault):
        def enable_auto_pack(self, *args, **kwargs):
            opened.append(self)
            raise RuntimeError("setup failed")

    monkeypatch.setattr(library, "KVault", Failing)
    with pytest.raises(RuntimeError, match="setup failed"):
        open_read_table(path, "meta", snapshot=True)
    assert is_disposed(opened[-1])


def test_a_reader_may_keep_no_connections(read):
    table = read(snapshot=True, reader_idle_limit=0, cache_kb=256)
    assert table.get("a") == 1
    assert table.reader_pool_stats()["idle_connections"] == 0


@pytest.mark.parametrize("snapshot", [True, False])
def test_a_missing_table_reads_as_empty_and_takes_nothing(path, read, snapshot):
    assert open_read_table(path, "events", snapshot=snapshot) is None
    table = read("events", snapshot=snapshot)
    assert table.get("k", "d") == "d"
    assert "k" not in table and len(table) == 0
    with pytest.raises(KeyError):
        table["k"]
    assert list(table.keys()) == list(table.items()) == list(table.values()) == []
    assert table.get_many(["a", "b"], 0) == [0, 0]
    assert table.flush_cache() == 0
    assert table.checkpoint() is None and table.enable_auto_pack() is None
    for write in (
        lambda: table.put("k", 1),
        lambda: table.__setitem__("k", 1),
        lambda: table.put_many([("k", 1)]),
        lambda: table.delete("k"),
        lambda: table.update({"k": 1}),
        lambda: table.clear(),
    ):
        with pytest.raises(PermissionError):
            write()
    assert not is_disposed(table)
    dispose(table)
    assert is_disposed(table)
