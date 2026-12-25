"""Unit tests for :mod:`kohakuterrarium.session.vault.pages`."""

import sqlite3
from contextlib import closing

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.vault.pages import PAGE_SIZE, page_size, shrink_pages
from tests.helpers.system.other_process import run_elsewhere

IMPORT = """
import sys
from pathlib import Path
from kohakuterrarium.session.vault.pages import page_size, shrink_pages
"""
SHRINK = IMPORT + "shrink_pages(Path(sys.argv[1]))"
SIZE = IMPORT + "print(page_size(Path(sys.argv[1])))"


def _vault(path, size):
    vault = KVault(str(path), table="t", page_size=size)
    vault.enable_auto_pack()
    return vault


def _filled(path, size):
    with closing(_vault(path, size)) as vault:
        vault.put_many([(f"k{n}", {"n": n, "text": "x" * n}) for n in range(300)])
    return path


@pytest.mark.parametrize("size", [512, 4096, 32768, 65536])
def test_page_size_is_read_from_the_header(tmp_path, size):
    path = tmp_path / "v.db"
    with closing(sqlite3.connect(path)) as db:
        db.execute(f"PRAGMA page_size = {size}")
        db.execute("CREATE TABLE t (a)")
    assert page_size(path) == size


def test_a_missing_or_empty_file_has_no_page_size(tmp_path):
    assert page_size(tmp_path / "none.db") == 0
    (tmp_path / "empty.db").touch()
    assert page_size(tmp_path / "empty.db") == 0
    shrink_pages(tmp_path / "none.db")
    assert not (tmp_path / "none.db").exists()


def test_large_pages_become_small_and_every_row_stays(tmp_path):
    path = _filled(tmp_path / "v.db", 32768)
    shrink_pages(path)
    assert page_size(path) == PAGE_SIZE
    with closing(_vault(path, PAGE_SIZE)) as vault:
        assert vault["k7"] == {"n": 7, "text": "x" * 7}
        assert len(vault) == 300
        vault["later"] = 1


def test_a_file_in_use_is_left_alone(tmp_path):
    path = _filled(tmp_path / "v.db", 32768)
    with closing(_vault(path, 32768)) as user:
        user["mine"] = 1
        run_elsewhere(SHRINK, path)
        assert int(run_elsewhere(SIZE, path)) == 32768
        user["mine"] = 2
        assert user["mine"] == 2
    shrink_pages(path)
    assert page_size(path) == PAGE_SIZE


def test_what_is_no_database_is_left_as_it_is(tmp_path):
    path = tmp_path / "broken.db"
    path.write_bytes(b"not a database, " + b"\x80\x00" + b" but long enough")
    before = path.read_bytes()
    shrink_pages(path)
    assert path.read_bytes() == before
