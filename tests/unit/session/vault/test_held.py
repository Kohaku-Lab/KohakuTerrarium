"""Unit tests for :mod:`kohakuterrarium.session.vault.held`."""

import threading
from contextlib import closing, contextmanager

import pytest
from kohakuvault import KohakuVaultError, KVault, Vault

from kohakuterrarium.session.store.events.flush import EventFlushPipeline
from kohakuterrarium.session.vault.held import HeldWrites, writes as held_writes
from tests.helpers.system.other_process import run_elsewhere

REFUSE = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
for event in ("INSERT", "DELETE"):
    db.execute(
        f"CREATE TRIGGER no_{event} BEFORE {event} ON t "
        "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
    )
db.close()
"""
TAKE = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
for event in ("INSERT", "DELETE"):
    db.execute(f"DROP TRIGGER no_{event}")
db.close()
"""


class _NoTimer:
    def __init__(self, seconds, act):
        self.daemon = False

    def start(self):
        pass

    def cancel(self):
        pass


@contextmanager
def _opened(writes, path):
    """The file at ``path`` as a session has it open."""
    file = Vault(path)
    writes.open(file)
    try:
        yield file
    finally:
        writes.let_go()


def _contents(table):
    rows = {key.decode(): value for key, value in table.items()}
    keys = [key.decode() for key in table.keys()]
    assert keys == list(rows) and len(table) == len(rows)
    assert table.get_many(["a", "b", "c", "d"]) == [rows.get(k) for k in "abcd"]
    assert [key in table for key in "abcd"] == [key in rows for key in "abcd"]
    return rows


# A deleted row that comes back or a row lost because it was deleted before would
# give a session another state than it had.
@pytest.mark.parametrize("buffers", [False, True])
def test_changes_made_while_the_file_refuses_read_and_end_as_usual(tmp_path, buffers):
    path = str(tmp_path / "f.db")
    writes = HeldWrites(timer_factory=_NoTimer)
    with _opened(writes, path):
        table = writes.table("t", buffers=buffers)
        table.put_many([("a", 1), ("b", 1), ("c", 1)])
        table.flush_cache()
        run_elsewhere(REFUSE, path)
        assert table.delete("a") and not table.delete("a")
        table["b"] = 2
        assert table.pop("c") == 1 and table.pop("c", None) is None
        table.update({"c": 3, "d": 4})
        table.delete("d")
        expected = {"b": 2, "c": 3}
        assert _contents(table) == expected
        with pytest.raises(Exception, match="disk is full"):
            writes.commit()
        assert _contents(table) == expected
        run_elsewhere(TAKE, path)
        writes.commit()
        assert writes.failure is None and _contents(table) == expected
        table["a"] = 5
        table.flush_cache()
        with closing(KVault(path, table="t")) as other:
            other.enable_auto_pack()
            assert {k.decode(): v for k, v in other.items()} == {**expected, "a": 5}


def _die(vault):
    """Nothing reaches the file through ``vault`` any more."""

    def batch():
        raise KohakuVaultError("SQLite error: disk I/O error")

    vault.batch = batch


class _File:
    """A file that is opened anew, as when its drive is back."""

    def __init__(self, path):
        self.path, self.there, self.takes = str(path), True, True
        self.made = 0

    def found(self):
        return 1 if self.there else None

    def reaches(self):
        return True

    def missing(self, recent):
        return {}

    def prepare(self):
        pass

    def open(self):
        if not self.takes:
            raise OSError("database or disk is full")
        self.made += 1
        return Vault(self.path)

    def opened(self):
        pass

    def written(self):
        pass


def test_a_file_that_did_not_open_again_is_tried_until_it_does(tmp_path):
    """Whatever kept it from opening, also a full disk, which else is no dead file."""
    file = _File(tmp_path / "f.db")
    writes = HeldWrites(file=file, timer_factory=_NoTimer)
    writes.open(file.open())
    table = writes.table("t")
    table["a"] = 1
    _die(writes.vault)
    file.takes = False
    table["b"] = 2
    for _ in range(3):
        with pytest.raises(Exception):
            writes.commit()
        assert table["b"] == 2
    table.delete("b")
    table["c"] = 3
    file.takes = True
    writes.commit()
    assert file.made == 2 and writes.failure is None
    assert _contents(table) == {"a": 1, "c": 3}
    table["d"] = 4
    writes.let_go()
    with closing(KVault(file.path, table="t")) as other:
        other.enable_auto_pack()
        assert {k.decode(): v for k, v in other.items()} == {"a": 1, "c": 3, "d": 4}


def test_no_file_is_made_in_place_of_one_that_goes_away_meanwhile(tmp_path):
    """An empty session would stand where the drive was, with the newest rows in it."""
    file = _File(tmp_path / "f.db")
    writes = HeldWrites(file=file, timer_factory=_NoTimer)
    writes.open(file.open())
    table = writes.table("t")
    table["a"] = 1
    _die(writes.vault)
    table["b"] = 2
    looks = iter([1, None])
    file.found = lambda: next(looks)
    with pytest.raises(Exception, match="not there"):
        writes.commit()
    assert file.made == 1
    file.found = lambda: 1
    writes.commit()
    assert file.made == 2 and _contents(table) == {"a": 1, "b": 2}
    writes.let_go()


def test_a_thread_that_writes_much_as_one_holds_up_nobody(tmp_path):
    """Its rows wait; those of the others are in the file at once."""
    writes = HeldWrites(timer_factory=_NoTimer)
    path = tmp_path / "f.db"
    with _opened(writes, path):
        first, second = writes.table("t"), writes.table("u")
        entered, leave = threading.Event(), threading.Event()

        def much():
            with writes.as_one():
                first["a"] = 1
                entered.set()
                assert leave.wait(30)
                second["a"] = 1

        thread = threading.Thread(target=much)
        thread.start()
        try:
            assert entered.wait(30)
            second["b"] = 2
            assert _in_file(path, "t") == {} and _in_file(path, "u") == {b"b": 2}
            # What another thread writes over a row of it does not wait for it.
            first["a"] = 3
            assert _in_file(path, "t") == {b"a": 3}
        finally:
            leave.set()
            thread.join(30)
        assert _in_file(path, "u") == {b"a": 1, b"b": 2}
        assert first["a"] == 3 and second["a"] == 1


def test_the_first_of_two_groups_is_never_in_the_file_by_halves(tmp_path):
    """Rows of a group that has ended wait, and one that is open replaces some."""
    path = tmp_path / "f.db"
    writes = HeldWrites(timer_factory=_NoTimer)
    with _opened(writes, path):
        EventFlushPipeline(writes, every_n=0, every_seconds=60, timer_factory=_NoTimer)
        first, second = writes.table("t"), writes.table("u")
        with writes.soon():
            with writes.as_one():
                first["a"], second["a"] = 1, 1
            with writes.as_one():
                first["a"] = 2
                _on_another_thread(writes.commit)
                assert _in_file(path, "t") == _in_file(path, "u") == {b"a": 1}
                second["a"] = 2
        writes.commit()
        assert _in_file(path, "t") == _in_file(path, "u") == {b"a": 2}


def test_no_row_overtakes_one_that_an_open_group_replaced(tmp_path):
    """The row waited because the file refused it, and it is the only one that did."""
    path = tmp_path / "f.db"
    writes = HeldWrites(timer_factory=_NoTimer)
    with _opened(writes, path):
        first, second = writes.table("t"), writes.table("u")
        run_elsewhere(REFUSE, str(path))
        first["a"] = 1
        run_elsewhere(TAKE, str(path))
        with writes.as_one():
            first["a"] = 2

            def later():
                with pytest.raises(KohakuVaultError):
                    writes.commit()
                second["b"] = 1

            _on_another_thread(later)
            assert _in_file(path, "u") == {}
        writes.commit()
        assert writes.failure is None
        assert _in_file(path, "t") == {b"a": 2} and _in_file(path, "u") == {b"b": 1}


def test_a_group_that_begins_with_a_commit_leaves_no_half_of_another(tmp_path):
    """It replaces a row after the commit has looked for groups, before it writes."""
    path = tmp_path / "f.db"
    writes = HeldWrites(timer_factory=_NoTimer)
    begun, leave = threading.Event(), threading.Event()
    with _opened(writes, path) as file:
        first, second = writes.table("t"), writes.table("u")
        run_elsewhere(REFUSE, str(path))
        with writes.as_one():
            first["a"], second["a"] = 1, 1
        run_elsewhere(TAKE, str(path))

        def group():
            with writes.as_one():
                first["a"] = 2
                begun.set()
                assert leave.wait(30)
                second["a"] = 2

        batch, thread = file.batch, threading.Thread(target=group)

        def begins():
            thread.start()
            assert begun.wait(30)
            return batch()

        file.batch = begins
        try:
            with pytest.raises(KohakuVaultError):
                writes.commit()
            assert _in_file(path, "t") == _in_file(path, "u") == {}
        finally:
            file.batch = batch
            leave.set()
            thread.join(30)
        writes.commit()
        assert _in_file(path, "t") == _in_file(path, "u") == {b"a": 2}


def _in_file(path, name):
    """The rows of a table as somebody finds them who knows of nothing that waits."""
    with KVault(path, table=name, read_only=True) as table:
        return dict(table.items())


def _on_another_thread(act):
    thread = threading.Thread(target=act)
    thread.start()
    thread.join(30)
    assert not thread.is_alive()


def test_a_group_takes_no_row_away_from_those_written_after_it(tmp_path):
    """An event would be in the file without the branch path it names."""
    path = str(tmp_path / "f.db")
    writes = HeldWrites(timer_factory=_NoTimer)
    with _opened(writes, path), closing(Vault(path)) as other:
        paths = writes.table("paths", buffers=True)
        events = writes.table("events", buffers=True)
        there = other.kv("events"), other.kv("paths")
        paths["p"] = 1
        events["1"] = "names p"
        with writes.as_one():
            paths["p"] = 2
            _on_another_thread(writes.commit)
            assert [len(table) for table in there] == [1, 1]
        # The same when the file takes rows again in the middle of the group.
        run_elsewhere(REFUSE.replace(" ON t ", " ON events "), path)
        paths["q"] = 1
        events["2"] = "names q"
        with pytest.raises(Exception, match="disk is full"):
            writes.commit()
        with writes.as_one():
            paths["q"] = 2
            paths["p"] = 3
            events["3"] = "names p"
            run_elsewhere(TAKE, path)
            with pytest.raises(Exception, match="disk is full"):
                writes.commit()
            assert len(there[0]) == 1
        writes.commit()
        assert writes.failure is None and paths["q"] == 2
        assert [len(table) for table in there] == [3, 2]


def test_what_is_put_while_a_commit_is_made_is_not_taken_for_written(tmp_path):
    """A row that took the place of one just written would be lost with it."""
    path = tmp_path / "f.db"
    writes = HeldWrites(timer_factory=_NoTimer)
    with _opened(writes, path):
        table = writes.table("t", buffers=True)
        last, lost = 3000, []

        def put(name):
            before = {}
            for number in range(1, last + 1):
                for key in (name + "a", name + "b"):
                    if table.get(key) != before.get(key):
                        lost.append((key, before[key]))
                    table[key] = before[key] = number
                if number % 7 == 0:
                    table.delete(name + "b")
                    del before[name + "b"]

        # They end by themselves: macOS may leave a commit without its turn for long.
        threads = [threading.Thread(target=put, args=(name,)) for name in "xy"]
        for thread in threads:
            thread.start()
        while any(thread.is_alive() for thread in threads):
            writes.commit()
        writes.commit()
        expected = {name + key: last for name in "xy" for key in "ab"}
        found = {key.decode(): value for key, value in table.items()}
        assert (lost, found) == ([], expected)
        assert _in_file(path, "t") == dict(table.items())


def test_more_rows_than_a_table_keeps_go_in_with_several_commits(tmp_path, monkeypatch):
    """A fork, or whoever writes a whole history, does not count what waits."""
    monkeypatch.setattr(held_writes, "KEPT_BYTES", 100_000)
    writes = HeldWrites(timer_factory=_NoTimer)
    with _opened(writes, tmp_path / "f.db"):
        table = writes.table("t", buffers=True)
        rows = {f"k{number:03d}": "x" * 9_000 for number in range(60)}
        table.put_many(list(rows.items()))
        assert {key.decode(): value for key, value in table.items()} == rows
        writes.commit()
        # What belongs together is never written by halves.
        with pytest.raises(KohakuVaultError), writes.as_one():
            table.put_many([(f"g{number:03d}", "x" * 9_000) for number in range(60)])
