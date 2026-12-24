"""The tables of a session file as a store opens them."""

from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.table_policy import (
    DEFAULT_TABLE_POLICY,
    TablePolicy,
)
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from kohakuterrarium.session.vault.pages import PAGE_SIZE, page_size


def test_a_new_file_has_the_page_size_of_sessions(store):
    store.meta["k"] = {"packed": True}
    assert store.meta["k"] == {"packed": True}
    assert page_size(Path(store.path)) == PAGE_SIZE


def test_a_table_may_get_sizes_of_its_own(open_store):
    store = open_store(table_policy={"jobs": TablePolicy(reader_idle_limit=0)})
    store.save_job("j", {"name": "bash"})
    assert store.load_job("j")["name"] == "bash"
    assert store.jobs.reader_pool_stats()["idle_connections"] == 0
    assert DEFAULT_TABLE_POLICY["jobs"].reader_idle_limit > 0
    with pytest.raises(ValueError, match="evnets"):
        open_store(table_policy={"evnets": TablePolicy()})


def test_read_only_open_never_creates_tables(tmp_path):
    path = tmp_path / "s.kohakutr"
    with closing(KVault(str(path), table="meta")) as meta:
        meta.enable_auto_pack()
        meta["k"] = 1
    before = path.read_bytes()
    with closing(SessionStore.open_readonly(path)) as store:
        assert store.meta.get("k") == 1
        for name in set(TABLE_NAMES) - {"meta", "conversation"}:
            assert list(getattr(store, name).keys()) == []
        assert store.load_conversation("a") is None
        assert store.get_events("a") == []
    assert path.read_bytes() == before
