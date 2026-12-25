"""Rows read and copied in batches, where one damaged row costs only itself."""

import sqlite3
from contextlib import closing

import pytest
from kohakuvault import KohakuVaultError, KVault

import kohakuterrarium.session.vault.io as vault_io
from kohakuterrarium.session.vault.io import (
    copy_rows,
    key_text,
    read_prefix,
    read_values,
    write_rows,
)


@pytest.fixture
def open_table(tmp_path):
    """Open tables of one file; each is closed in the end."""
    opened = []

    def open_table(name="t"):
        table = KVault(str(tmp_path / "s.db"), table=name)
        table.enable_auto_pack()
        opened.append(table)
        return table

    yield open_table
    for table in opened:
        table.close()


@pytest.fixture
def table(open_table):
    return open_table()


# One lost its head, so that its bytes come back; the other makes the read fail.
@pytest.fixture(params=["894B0101", "894B010400000000564B81A1"], ids=["bytes", "error"])
def damaged(open_table, tmp_path, request):
    """The rows ``a``, ``b`` and ``c``, of which ``b`` has lost its content."""
    table = open_table()
    table.put_many([("a", 1), ("b", 2), ("c", 3)])
    table.close()
    with closing(sqlite3.connect(tmp_path / "s.db")) as db, db:
        db.execute(
            f"UPDATE t SET value = x'{request.param}' WHERE CAST(key AS TEXT) = 'b'"
        )
    return open_table()


@pytest.fixture
def batches(monkeypatch):
    """The size of every batch that is read from now on."""
    sizes = []
    get_many = KVault.get_many

    def counted(table, keys, *args, **kwargs):
        sizes.append(len(keys))
        return get_many(table, keys, *args, **kwargs)

    monkeypatch.setattr(KVault, "get_many", counted)
    return sizes


# ── reading ───────────────────────────────────────────────────────


def test_present_keys_come_in_the_order_asked(table):
    table.put_many([("b", 2), ("a", 1), ("c", None)])
    rows = list(read_values(table, ["c", "absent", "a", "b"]))
    assert rows == [("c", None), ("a", 1), ("b", 2)]
    assert list(read_values(table, [])) == []


def test_a_prefix_gives_every_row_under_it_in_growing_batches(table, batches):
    table.put_many([(f"e{i:06d}", i) for i in range(12_345)])
    table["f"] = -1
    rows = list(read_prefix(table, "e"))
    assert [(key_text(key), value) for key, value in rows] == [
        (f"e{i:06d}", i) for i in range(12_345)
    ]
    assert batches[:6] == [16, 32, 64, 128, 256, 256] and max(batches) == 256
    assert len(list(read_prefix(table))) == 12_346


def test_a_scan_that_stops_early_reads_one_batch(table, batches):
    table.put_many([(f"k{i:02d}", i) for i in range(60)])
    assert next(read_prefix(table, "k")) == (b"k00", 0)
    assert batches == [16]


def test_a_damaged_row_is_left_out_and_told(damaged, caplog):
    told = []
    keys = ["a", "b", "c", "gone"]
    rows = read_values(damaged, keys, on_unreadable=lambda key, _: told.append(key))
    assert list(rows) == [("a", 1), ("c", 3)]
    assert told == ["b"]
    assert not caplog.records
    assert [value for _, value in read_prefix(damaged)] == [1, 3]
    assert len(caplog.records) == 1


def test_a_strict_read_stops_at_a_damaged_row(damaged):
    with pytest.raises((ValueError, KohakuVaultError)):
        list(read_values(damaged, ["a", "b"], strict=True))


# ── writing ───────────────────────────────────────────────────────


def test_rows_are_written_as_one_batch(table, monkeypatch):
    sizes = []
    put_many = KVault.put_many

    def counted(vault, rows):
        sizes.append(len(rows))
        return put_many(vault, rows)

    monkeypatch.setattr(KVault, "put_many", counted)
    assert write_rows(table, []) == 0
    assert write_rows(table, [("a", 1), ("b", 2)]) == 2
    assert sizes == [2]
    assert table.get_many(["a", "b"]) == [1, 2]


def test_a_file_that_takes_no_rows_is_an_error(table, tmp_path):
    with closing(sqlite3.connect(tmp_path / "s.db")) as db:
        db.execute(
            "CREATE TRIGGER full BEFORE INSERT ON t "
            "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
        )
    with pytest.raises(KohakuVaultError, match="full"):
        write_rows(table, [("a", b"1"), ("b", b"2")])


def test_a_row_that_cannot_be_stored_costs_only_itself():
    class Picky(dict):
        def put_many(self, rows):
            raise ValueError("batch rejected")

        def __setitem__(self, key, value):
            if key == "bad":
                raise ValueError("row rejected")
            super().__setitem__(key, value)

    table = Picky()
    assert write_rows(table, [("a", 1), ("bad", 2), ("c", 3)]) == 2
    assert table == {"a": 1, "c": 3}


def test_copies_have_all_rows_or_those_that_are_named(open_table, monkeypatch):
    monkeypatch.setattr(vault_io, "READ_CHUNK", 3)
    source, whole, some = open_table("src"), open_table("dst"), open_table("sel")
    rows = [(f"k{i}", {"i": i}) for i in range(8)]
    source.put_many(rows)
    assert copy_rows(source, whole) == 8
    assert [(key_text(k), v) for k, v in whole.items()] == rows
    assert copy_rows(source, some, ["k3", "missing", "k1"]) == 2
    assert [key_text(key) for key in some.keys()] == ["k1", "k3"]
