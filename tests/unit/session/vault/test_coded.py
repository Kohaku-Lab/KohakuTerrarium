"""Value-coded table wrapper against a real KVault."""

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.vault.coded import CodedTable
from kohakuterrarium.session.vault.handles import dispose, is_disposed


def _encode(value):
    return {"stored": value}


def _decode_many(values):
    return [value["stored"] for value in values]


@pytest.fixture
def tables(tmp_path):
    raw = KVault(str(tmp_path / "t.kvault"), table="t")
    raw.enable_auto_pack()
    coded = CodedTable(raw, encode=_encode, decode_many=_decode_many)
    yield raw, coded
    if not is_disposed(raw):
        raw.close()


def test_every_write_is_encoded_and_every_read_decoded(tables):
    raw, coded = tables
    coded["a"] = 1
    coded.put("b", 2)
    coded.put_many([("c", 3), ("d", 4)])
    coded.update({"e": 5}, f=6)
    assert coded.setdefault("g", 7) == 7
    assert coded.setdefault("g", 8) == 7
    assert {key.decode(): raw[key] for key in raw.keys()} == {
        name: {"stored": number} for number, name in enumerate("abcdefg", start=1)
    }

    assert coded["a"] == 1
    assert coded.get("b") == 2
    missing = object()
    assert coded.get("nope", missing) is missing
    assert coded.get_many(["a", "nope", "c"], missing) == [1, missing, 3]
    assert [(key.decode(), value) for key, value in coded.items(prefix="c")] == [
        ("c", 3)
    ]
    assert sorted(coded.values()) == [1, 2, 3, 4, 5, 6, 7]
    assert coded.pop("d") == 4
    assert coded.pop("d", missing) is missing
    assert "d" not in coded and "a" in coded
    del coded["a"]
    assert len(coded) == len(raw) == 5
    assert sorted(key.decode() for key in coded) == ["b", "c", "e", "f", "g"]


def test_everything_else_is_the_wrapped_tables_own(tables):
    raw, coded = tables
    assert coded.auto_pack_enabled() == raw.auto_pack_enabled()
    calls = []
    original = raw.get_many

    def counted(keys, default=None):
        calls.append(list(keys))
        return original(keys, default)

    # Replacing a method on the wrapper replaces it for the wrapped table too.
    coded.get_many = counted
    coded["a"] = 1
    assert coded.get_many(["a"]) == [1]
    assert calls == [["a"]]
    del coded.get_many
    assert "get_many" not in vars(raw)


def test_disposing_the_wrapper_releases_the_wrapped_table(tables):
    raw, coded = tables
    assert not is_disposed(coded)
    assert dispose(coded) is True
    assert is_disposed(coded) and is_disposed(raw)
