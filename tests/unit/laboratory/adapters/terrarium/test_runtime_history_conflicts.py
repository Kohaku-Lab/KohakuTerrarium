"""History-mutation conflict dispatch in the worker-side runtime adapter.

Companion to ``test_runtime_ops.py`` (split to respect the test-file
size cap); same harness — a real Terrarium engine from
``TestTerrariumBuilder`` with ``creature.agent`` stubbed per op. Covers:
``on_busy`` forwarding and the
coded-conflict error envelope.
"""

from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import HistoryMutationConflictError
from kohakuterrarium.laboratory.adapters.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

from tests.unit.laboratory.adapters.terrarium.test_runtime_ops import (
    _FakeNode,
    _msg,
)
from kohakuterrarium.errors import ConflictError


async def _make_adapter():
    engine = await (
        TestTerrariumBuilder().with_creature("alice", responses=["hi"]).build()
    )
    return TerrariumRuntimeAdapter(engine, _FakeNode())


class TestMutationBusyPolicyForwarding:
    async def test_regenerate_forwards_on_busy(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            seen = {}

            async def _regen(**kw):
                seen.update(kw)

            creature.agent = SimpleNamespace(
                is_running=False, regenerate_last_response=_regen
            )
            out = await adapter._dispatch(
                _msg(
                    "regenerate",
                    {
                        "creature_id": "alice",
                        "on_busy": "clear",
                    },
                )
            )
            assert out["status"] == "completed"
            assert seen["on_busy"] == "clear"
        finally:
            await adapter._engine.shutdown()

    async def test_regenerate_defaults_when_fields_absent(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            seen = {}

            async def _regen(**kw):
                seen.update(kw)

            creature.agent = SimpleNamespace(
                is_running=False, regenerate_last_response=_regen
            )
            await adapter._dispatch(_msg("regenerate", {"creature_id": "alice"}))
            assert seen["on_busy"] == "reject"
            assert "on_jobs" not in seen
        finally:
            await adapter._engine.shutdown()

    async def test_edit_message_forwards_on_busy(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            seen = {}

            async def _edit(msg_idx, content, **kw):
                seen.update(kw)
                return True

            creature.agent = SimpleNamespace(is_running=False, edit_and_rerun=_edit)
            out = await adapter._dispatch(
                _msg(
                    "edit_message",
                    {
                        "creature_id": "alice",
                        "msg_idx": 2,
                        "content": "fixed",
                        "on_busy": "clear",
                    },
                )
            )
            assert out["status"] == "completed"
            assert seen["on_busy"] == "clear"
        finally:
            await adapter._engine.shutdown()


class TestCodedConflictEnvelope:
    async def test_history_conflict_includes_code_and_data(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")

            async def _regen(**kw):
                raise HistoryMutationConflictError(
                    "jobs running",
                    code="jobs_running",
                    data={"jobs": [{"id": "j1"}]},
                )

            creature.agent = SimpleNamespace(
                is_running=False, regenerate_last_response=_regen
            )
            out = await adapter._dispatch(_msg("regenerate", {"creature_id": "alice"}))
            assert out["error"]["kind"] == "conflict"
            assert out["error"]["message"] == "jobs running"
            assert out["error"]["code"] == "jobs_running"
            assert out["error"]["data"] == {"jobs": [{"id": "j1"}]}
        finally:
            await adapter._engine.shutdown()

    async def test_plain_conflict_omits_code_and_data(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")

            async def _edit(msg_idx, content, **kw):
                raise ConflictError("busy")

            creature.agent = SimpleNamespace(is_running=False, edit_and_rerun=_edit)
            out = await adapter._dispatch(
                _msg(
                    "edit_message",
                    {
                        "creature_id": "alice",
                        "msg_idx": 0,
                        "content": "x",
                    },
                )
            )
            assert out["error"]["kind"] == "conflict"
            assert out["error"]["message"] == "busy"
            assert "code" not in out["error"]
            assert "data" not in out["error"]
        finally:
            await adapter._engine.shutdown()


class TestRemoteRoundTrip:
    """Worker envelope -> remote service rebuild round trip."""

    async def test_coded_conflict_rebuilds_end_to_end(self):
        from tests.unit.terrarium.service.test_remote import (
            _FakeDemux,
            _FakeSender,
        )
        from kohakuterrarium.terrarium.service.remote import (
            RemoteTerrariumService,
        )

        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")

            async def _regen(**kw):
                raise HistoryMutationConflictError(
                    "turn active",
                    code="turn_active",
                    data={"turn": 3},
                )

            creature.agent = SimpleNamespace(
                is_running=False, regenerate_last_response=_regen
            )
            envelope = await adapter._dispatch(
                _msg("regenerate", {"creature_id": "alice"})
            )
            remote = RemoteTerrariumService(
                sender=_FakeSender({"regenerate": envelope}),
                target_node="worker-1",
                demux=_FakeDemux(),
            )
            with pytest.raises(HistoryMutationConflictError) as ei:
                await remote.regenerate("alice")
            assert ei.value.code == "turn_active"
            assert ei.value.data == {"turn": 3}
            assert ei.value.detail()["turn"] == 3
        finally:
            await adapter._engine.shutdown()
