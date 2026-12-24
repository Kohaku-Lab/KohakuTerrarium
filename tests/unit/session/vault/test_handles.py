"""A released table leaves its file free, and one that is not says so."""

import os
import threading

import numpy as np
import pytest
from kohakuvault import KVault, TextVault, VectorKVault

from kohakuterrarium.session.vault.handles import dispose, is_disposed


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


@pytest.mark.parametrize("opened", [_rows, _text, _vectors])
def test_a_disposed_table_leaves_its_file_free(tmp_path, opened):
    path = tmp_path / "t.db"
    table = opened(str(path))
    assert not is_disposed(table)
    assert dispose(table) is True
    assert is_disposed(table)
    os.replace(path, tmp_path / "moved.db")
    assert dispose(table) is True


def test_a_table_whose_flush_worker_lives_on_is_not_proven_free(tmp_path):
    table = _rows(str(tmp_path / "t.db"))
    stop = threading.Event()
    worker = threading.Thread(target=stop.wait, args=(30,), daemon=True)
    # The close gives up on it at once rather than after seconds.
    worker.join = lambda timeout=None: None
    worker.start()
    table._daemon_thread = worker
    try:
        assert dispose(table) is False
        assert is_disposed(table)
    finally:
        stop.set()
        threading.Thread.join(worker, 5)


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
