"""Atomic transfer and controller-mirror boundaries for remote resume."""

import base64
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from aiofiles.base import AiofilesContextManager

from kohakuterrarium.api.routes.persistence.resume import (
    remote_transfer as transfer_mod,
)
from kohakuterrarium.api.routes.persistence.resume import remote as remote_mod
from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.migrations import ensure_latest_version
from kohakuterrarium.session.store import SessionStore
from tests.helpers.system.other_process import run_elsewhere


class _Host:
    """A host that keeps no login open; each test answers its requests."""

    def expect(self, *_request, within):
        return SimpleNamespace(close=lambda: None)


def _saved(path):
    """The closed file of a session at ``path``."""
    with closing(SessionStore(path)) as store:
        store.append_event("a", "user_message", {"content": "one"})
    return path


def _request_without_mirror():
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace()))


def test_index_failure_rolls_back_store_and_index(monkeypatch, tmp_path):
    path = tmp_path / "saved.kohakutr"
    store = SessionStore(path)
    store.init_meta("saved", "agent", "/cfg", "/old", ["alice"])
    store.meta["conversation_open"] = False
    store.meta["status"] = "stopped"
    store.meta["last_active"] = "before"
    store.close(update_status=False)

    index = remote_mod.get_session_index_default(tmp_path)
    original_index_row = index.get(path.name)
    original_meta = remote_mod.read_session_meta(path)
    monkeypatch.setattr(remote_mod, "push_index_update", lambda *_args: None)

    with pytest.raises(RuntimeError, match="session index update failed"):
        remote_mod.persist_remote_workspace_meta(
            path,
            {
                "pwd": "/new",
                "conversation_open": True,
                "status": "running",
                "last_active": "after",
            },
            "w1",
        )

    restored_meta = remote_mod.read_session_meta(path)
    for key in remote_mod._MIRROR_KEYS:
        assert restored_meta.get(key) == original_meta.get(key)
    assert index.get(path.name) == original_index_row


def test_undoing_a_resume_reaches_the_file_the_session_was_converted_into(tmp_path):
    path, before = tmp_path / "saved.kohakutr", {"machine": "w1", "team": ["w1", "w2"]}
    with closing(SessionStore(path)) as store:
        store.meta["format_version"] = 3
        store.init_meta("saved", "agent", "/cfg", "/old", ["alice"])
        store.meta.update({"on_node": "w1", TEAM_KEY: before["team"]})
    snapshot = remote_mod.snapshot_mirror(path)

    converted = Path(ensure_latest_version(path))
    with closing(SessionStore(converted)) as store:
        store.meta.update({"on_node": "_host", TEAM_KEY: []})
    remote_mod.rollback_remote_workspace_meta(snapshot)

    now = remote_mod.read_session_meta(converted)
    assert {"machine": now["on_node"], "team": now[TEAM_KEY]} == before
    index = remote_mod.get_session_index_default(tmp_path)
    assert [row["filename"] for row in index.iter_entries()] == [converted.name]


async def test_source_close_error_is_404_and_aborts_before_commit(
    tmp_path, monkeypatch
):
    source = _saved(tmp_path / "close-error.kohakutr")
    original_exit = AiofilesContextManager.__aexit__

    async def close_error(manager, *args):
        await original_exit(manager, *args)
        raise OSError("source close failed")

    class Host(_Host):
        def __init__(self):
            self.calls = []

        async def request(self, *, type, **kwargs):
            self.calls.append(type)
            if type == "write_begin":
                return {"transfer_id": "close-error"}
            if type == "write_commit":
                raise AssertionError("source must close before commit")
            return {}

    monkeypatch.setattr(AiofilesContextManager, "__aexit__", close_error)
    host = Host()
    with pytest.raises(HTTPException) as error:
        await transfer_mod.push_and_resume_member(
            host=host,
            request=_request_without_mirror(),
            path=source,
            on_node="w1",
        )
    assert error.value.status_code == 404
    assert "source close failed" in error.value.detail
    assert host.calls == ["write_begin", "write_chunk", "write_abort"]
    source.unlink()


async def test_a_worker_that_cannot_read_the_file_is_not_sent_it(tmp_path):
    source, host = _saved(tmp_path / "s.kohakutr"), _Host()
    host.lab_version_of = {"desk": "1.0"}.get
    with pytest.raises(HTTPException, match="'desk'.*`kt self-update`") as refused:
        await transfer_mod.push_and_resume_member(
            host=host,
            request=_request_without_mirror(),
            path=source,
            on_node="desk",
        )
    assert refused.value.status_code == 409


_WRITE_AND_DIE = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("PRAGMA wal_autocheckpoint=0")
db.execute("CREATE TABLE late (x)")
db.execute("INSERT INTO late VALUES ('in the log only')")
db.commit()
os._exit(0)
"""


async def test_what_is_only_in_the_log_is_sent_too(tmp_path):
    source, sent = _saved(tmp_path / "s.kohakutr"), bytearray()
    run_elsewhere(_WRITE_AND_DIE, source)

    class Host(_Host):
        async def request(self, *, type, body, **kwargs):
            if type == "write_begin":
                return {"transfer_id": "t"}
            if type == "write_chunk":
                sent.extend(base64.b64decode(body["bytes_b64"]))
                return {}
            raise OSError("enough")

    with pytest.raises(HTTPException):
        await transfer_mod.push_and_resume_member(
            host=Host(),
            request=_request_without_mirror(),
            path=source,
            on_node="w1",
        )
    arrived = tmp_path / "arrived.db"
    arrived.write_bytes(sent)
    with closing(sqlite3.connect(arrived)) as db:
        assert db.execute("SELECT x FROM late").fetchall() == [("in the log only",)]
    assert [one.name for one in tmp_path.glob("whole-*")] == []


async def test_transport_os_error_is_502_and_source_handle_is_closed(tmp_path):
    source = _saved(tmp_path / "source.kohakutr")

    class Host(_Host):
        async def request(self, **kwargs):
            raise OSError("transport disconnected")

    with pytest.raises(HTTPException) as error:
        await transfer_mod.push_and_resume_member(
            host=Host(),
            request=_request_without_mirror(),
            path=source,
            on_node="w1",
        )
    assert error.value.status_code == 502
    assert "transport disconnected" in error.value.detail
    source.unlink()
