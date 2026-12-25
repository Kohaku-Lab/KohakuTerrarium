"""Unit tests for :mod:`kohakuterrarium.session.vault.held`."""

from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.vault.held import HeldWrites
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
    with closing(KVault(path, table="t")) as raw:
        raw.enable_auto_pack()
        table = writes.table(raw, buffers=buffers)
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
