"""Deleting a session that was sent here, while another has the file or it is locked."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.session.occupancy.gate import (
    ResourceReleaseError,
    try_fast,
)
from kohakuterrarium.terrarium.engine.arrivals import Arrivals
from tests.unit.machines.files.file_mutation_enrollment_helpers import (
    assert_idle,
    wait_pending,
)


class _FakeNode:
    def register_app_extension(self, ns, handler):
        pass


class _FakeEngine:
    def __init__(self):
        self._session_stores = {}
        self._owned_sessions = set()
        self._creatures = {}
        self.arrivals = Arrivals()

    def list_creatures(self):
        return list(self._creatures.values())

    async def remove_creature(self, creature_id):
        self._creatures.pop(creature_id, None)


def _msg(type_, body=None):
    return AppMessage(
        namespace="terrarium.session",
        type=type_,
        body=body or {},
        sender_node="ctrl",
        request_id=None,
        in_reply_to=None,
    )


def _adapter(monkeypatch, tmp_path):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    engine = _FakeEngine()
    adapter = TerrariumSessionAdapter(engine, _FakeNode())
    return adapter, engine


@pytest.fixture
def sent(tmp_path):
    path = tmp_path / "resume" / "sess.kohakutr"
    path.parent.mkdir()
    path.write_bytes(b"session")
    return path


@pytest.mark.parametrize("verb", ["delete_transfer", "rollback_resume"])
@pytest.mark.parametrize("why", ["in use", "elsewhere", "another kind", "no name"])
async def test_only_a_session_sent_here_that_nobody_uses_is_deleted(
    tmp_path, monkeypatch, sent, verb, why
):
    adapter, engine = _adapter(monkeypatch, tmp_path)
    path = {
        "in use": sent,
        "elsewhere": tmp_path / "unrelated.kohakutr",
        "another kind": sent.with_name("note.txt"),
        "no name": None,
    }[why]
    if path is not None:
        path.write_bytes(b"keep")
    if why == "in use":
        engine._session_stores["live"] = SimpleNamespace(path=str(sent))
        one = SimpleNamespace(creature_id="one", graph_id="live")
        engine._creatures["one"] = one
    body = {"session_path": path and str(path), "resume_token": "of nobody"}
    out = await adapter._dispatch(_msg(verb, body))
    assert out["error"]["kind"] == "invalid"
    assert path is None or path.read_bytes() == b"keep"
    assert len(engine._creatures) == len(engine._session_stores) == (why == "in use")


async def test_what_lies_beside_a_deleted_session_stays(tmp_path, monkeypatch, sent):
    adapter, _engine = _adapter(monkeypatch, tmp_path)
    beside = sent.parent / "other" / "sess.kohakutr"
    own = sent.parent / "own" / "sess.kohakutr"
    for path in (beside, own):
        path.parent.mkdir()
        path.write_bytes(b"session")
    (own.parent / "picture.png").write_bytes(b"of its own")
    for path in (sent, own):
        body = {"session_path": str(path)}
        assert (await adapter._dispatch(_msg("delete_transfer", body)))["ok"] is True
    # A copy that has a folder of its own goes with it, any other one alone.
    assert [path.name for path in sent.parent.iterdir()] == ["other"]
    assert beside.read_bytes() == b"session"


async def test_a_file_that_may_still_be_open_stays(tmp_path, monkeypatch, sent):
    adapter, _engine = _adapter(monkeypatch, tmp_path)
    try_fast(sent, eligible=True).lease.finish(source_released=False)
    with pytest.raises(ResourceReleaseError):
        await adapter._dispatch_delete_transfer({"session_path": str(sent)})
    assert sent.exists()


async def test_a_locked_file_is_free_again_afterwards(tmp_path, monkeypatch, sent):
    adapter, _engine = _adapter(monkeypatch, tmp_path)
    real_unlink = Path.unlink

    def locked(self, *args, **kwargs):
        if self == sent:
            raise PermissionError(13, "locked")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", locked)
    with pytest.raises(PermissionError):
        await adapter._dispatch_delete_transfer({"session_path": str(sent)})
    assert sent.exists()
    assert_idle(sent)


async def test_one_that_was_called_off_while_it_waited_deletes_nothing(
    tmp_path, monkeypatch, sent
):
    adapter, _engine = _adapter(monkeypatch, tmp_path)
    has_it_open = try_fast(sent, eligible=True).lease
    try:
        body = {"session_path": str(sent)}
        deleting = asyncio.create_task(adapter._dispatch(_msg("delete_transfer", body)))
        await asyncio.to_thread(wait_pending, sent, 1)
        deleting.cancel()
        await asyncio.sleep(0)
        deleting.cancel()
        await asyncio.sleep(0.05)
        assert not deleting.done() and sent.exists()
    finally:
        has_it_open.finish(source_released=True)
    with pytest.raises(asyncio.CancelledError):
        await deleting
    assert sent.exists()
    assert_idle(sent)
