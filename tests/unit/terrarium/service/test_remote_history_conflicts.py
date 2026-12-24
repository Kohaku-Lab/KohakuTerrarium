"""History-mutation conflict behaviour in the remote service hop.

Companion to ``test_remote.py`` (split to respect the test-file size
cap): wire fields for ``on_busy`` and the coded-conflict
rebuild in ``_maybe_raise``."""

import pytest

from kohakuterrarium.errors import ConflictError, HistoryMutationConflictError
from kohakuterrarium.terrarium.service.remote import (
    RemoteTerrariumService,
    _maybe_raise,
)
from tests.unit.terrarium.service.test_remote import _FakeDemux, _FakeSender

_OK = {
    "status": "completed",
    "turn_index": 0,
    "branch_id": 1,
    "parent_branch_path": [],
}


def _make_remote(responses=None):
    return RemoteTerrariumService(
        sender=_FakeSender(responses),
        target_node="worker-1",
        demux=_FakeDemux(),
    )


class TestMaybeRaiseCodedConflict:
    def test_code_and_data_rebuild_history_conflict(self):
        err = {
            "kind": "conflict",
            "message": "jobs running",
            "code": "jobs_running",
            "data": {"jobs": [{"id": "j1"}]},
        }
        with pytest.raises(HistoryMutationConflictError) as ei:
            _maybe_raise({"error": err})
        assert ei.value.code == "jobs_running"
        assert ei.value.data == {"jobs": [{"id": "j1"}]}
        assert str(ei.value) == "jobs running"
        assert ei.value.detail() == {
            "code": "jobs_running",
            "message": "jobs running",
            "jobs": [{"id": "j1"}],
        }

    def test_code_without_data_still_rebuilds(self):
        err = {
            "kind": "conflict",
            "message": "finishing",
            "code": "compaction_finishing",
        }
        with pytest.raises(HistoryMutationConflictError) as ei:
            _maybe_raise({"error": err})
        assert ei.value.code == "compaction_finishing"
        assert ei.value.data == {}

    def test_plain_conflict_without_code_stays_plain(self):
        with pytest.raises(ConflictError) as ei:
            _maybe_raise({"error": {"kind": "conflict", "message": "busy"}})
        assert not isinstance(ei.value, HistoryMutationConflictError)
        assert str(ei.value) == "busy"

    def test_non_string_code_stays_plain_conflict(self):
        with pytest.raises(ConflictError) as ei:
            _maybe_raise({"error": {"kind": "conflict", "message": "x", "code": 7}})
        assert not isinstance(ei.value, HistoryMutationConflictError)


class TestMutationWireFields:

    async def test_regenerate_sends_on_busy(self):
        svc = _make_remote({"regenerate": dict(_OK)})
        await svc.regenerate("cid", turn_index=2, on_busy="clear")
        _, _, body = svc._sender.calls[0]
        assert body["on_busy"] == "clear"
        assert body["creature_id"] == "cid"

    async def test_regenerate_defaults_on_the_wire(self):
        svc = _make_remote({"regenerate": dict(_OK)})
        await svc.regenerate("cid")
        _, _, body = svc._sender.calls[0]
        assert body["on_busy"] == "reject"
        assert "on_jobs" not in body

    async def test_edit_message_sends_on_busy(self):
        svc = _make_remote({"edit_message": dict(_OK)})
        await svc.edit_message("cid", 0, "hi", user_position=1, on_busy="clear")
        _, _, body = svc._sender.calls[0]
        assert body["on_busy"] == "clear"
        assert "on_jobs" not in body

    async def test_coded_conflict_from_worker_raises_history_conflict(self):
        result = {
            "error": {
                "kind": "conflict",
                "message": "turn active",
                "code": "turn_active",
                "data": {"turn": 3},
            }
        }
        svc = _make_remote({"edit_message": result})
        with pytest.raises(HistoryMutationConflictError) as ei:
            await svc.edit_message("cid", 0, "hi")
        assert ei.value.code == "turn_active"
        assert ei.value.data == {"turn": 3}
