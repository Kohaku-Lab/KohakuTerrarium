"""A released handle leaves its file free, and one that is not says so."""

import os

import numpy as np
import pytest
from kohakuvault import KVault, TextVault, Vault, VectorKVault

from kohakuterrarium.session.vault.handles import dispose, is_disposed, let_go
from tests.helpers.system.other_process import run_elsewhere


def _rows(path):
    table = KVault(path, table="t")
    table["k"] = b"v"
    return table


def _text(path):
    table = TextVault(path, table="t")
    table.insert("searchable text", {"k": 1})
    return table


def _vectors(path):
    table = VectorKVault(path, table="t", dimensions=4)
    table.insert(np.ones(4, dtype=np.float32), b"row")
    return table


def _file(path):
    file = Vault(path)
    file.kv("t")["k"] = b"v"
    file.text("words").insert("searchable text", 1)
    return file


@pytest.mark.parametrize("opened", [_rows, _text, _vectors, _file])
def test_a_disposed_handle_leaves_its_file_free(tmp_path, opened):
    path = tmp_path / "t.db"
    handle = opened(str(path))
    assert not is_disposed(handle)
    assert dispose(handle) is True
    assert is_disposed(handle)
    os.replace(path, tmp_path / "moved.db")
    assert dispose(handle) is True


DAMAGED = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute(
    "CREATE TRIGGER damaged BEFORE INSERT ON t "
    "BEGIN SELECT RAISE(ABORT, 'database disk image is malformed'); END"
)
db.close()
"""


@pytest.mark.parametrize("release", [dispose, let_go])
def test_a_file_that_takes_nothing_more_is_released_all_the_same(tmp_path, release):
    path = tmp_path / "t.db"
    file = Vault(path)
    file.enable_cache()
    file.kv("t")["before"] = b"v"
    file.flush()
    run_elsewhere(DAMAGED, str(path))
    file.kv("t")["k"] = b"v"
    release(file)
    assert is_disposed(file)
    os.replace(path, tmp_path / "moved.db")


def test_any_other_handle_is_closed_and_its_failure_told():
    class Handle:
        _closed = False

        def close(self):
            self._closed = True

    class Broken:
        def close(self):
            raise OSError("release failed")

    handle = Handle()
    assert not is_disposed(handle)
    assert dispose(handle) is True
    assert is_disposed(handle)
    with pytest.raises(OSError, match="release failed"):
        dispose(Broken())
