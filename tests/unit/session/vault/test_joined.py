"""``JoinedTable`` shows rows under another key and touches no stored one."""

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.vault.handles import dispose, is_disposed
from kohakuterrarium.session.vault.io import key_text
from kohakuterrarium.session.vault.joined import JoinedTable


def test_rows_answer_to_the_shown_key_only(tmp_path):
    raw = KVault(str(tmp_path / "t.db"), table="t")
    raw.enable_auto_pack()
    raw.put_many([("a:0", 0), ("a:1", 1), ("b:0", 2), ("c:0", 3)])
    table = JoinedTable(raw, {"a:2": "b:0"})
    try:
        assert [key_text(k) for k in table] == ["a:0", "a:1", "a:2", "c:0"]
        assert [key_text(k) for k in table.keys(prefix="a:", limit=2)] == ["a:0", "a:1"]
        assert list(table.keys(prefix="b:")) == [] and len(table) == 4
        assert [v for _, v in table.items(prefix="a:")] == [0, 1, 2]
        assert list(table.values()) == [0, 1, 2, 3]
        assert table["a:2"] == table.get(b"a:2") == 2
        assert "a:2" in table and table.exists("a:0") and "b:0" not in table
        assert table.get("b:0", "none") == "none"
        assert table.get_many(["b:0", "a:2", "a:9"], "none") == ["none", 2, "none"]
        for hidden in (
            lambda: table["b:0"],
            lambda: table.put("b:0", 9),
            lambda: table.delete("b:0"),
        ):
            with pytest.raises(KeyError):
                hidden()

        table["a:2"] = 20
        table.put("a:3", 30)
        table.put_many([("a:1", 10)])
        assert (raw["b:0"], raw["a:3"], raw["a:1"]) == (20, 30, 10)
        table.delete("a:2")
        del table["a:3"]
        assert "b:0" not in raw and "a:3" not in raw and "a:2" not in table
    finally:
        assert dispose(table)
    assert is_disposed(table)
