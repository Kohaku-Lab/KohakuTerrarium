"""Per-creature + wiring + identity dispatch tests for
:class:`TerrariumRuntimeAdapter`.

Companion to `test_terrarium_runtime_adapter.py` (topology / lifecycle /
channel ops); split out to keep each file under the 600-line cap. Same
harness: a real :class:`Terrarium` engine via `TestTerrariumBuilder`,
a fake `LabRegistrar`, and `creature.agent` stubbed per-op where the
test-builder's `_FakeAgent` lacks the production agent surface.
"""

import json
from datetime import datetime
from types import SimpleNamespace


from kohakuterrarium.core.jobs.job import (
    JobResult,
    JobState,
    JobStatus,
    JobStore,
    JobType,
)
from kohakuterrarium.core.trigger_manager import TriggerManager
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger
from kohakuterrarium.session.pearls.record import new_version, publish_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.creatures.pearl_agents import RecordedAgent


class _FakeNode:
    def __init__(self, client_id=None):
        self.client_id = client_id
        self.registered = {}
        self.unregistered = []

    def register_app_extension(self, ns, handler):
        self.registered[ns] = handler

    def unregister_app_extension(self, ns):
        self.unregistered.append(ns)
        self.registered.pop(ns, None)


def _msg(type_, body=None, sender="ctrl") -> AppMessage:
    return AppMessage(
        namespace=TerrariumRuntimeAdapter.NAMESPACE,
        type=type_,
        body=body or {},
        sender_node=sender,
        request_id=None,
        in_reply_to=None,
    )


async def _make_adapter():
    engine = await (
        TestTerrariumBuilder()
        .with_creature("alice", responses=["hi"])
        .with_creature("bob")
        .with_channel("chat")
        .with_connection("alice", "bob", channel="chat")
        .build()
    )
    return TerrariumRuntimeAdapter(engine, _FakeNode())


# ── pearls ──────────────────────────────────────────────────────


class TestPearls:
    async def test_versions_are_listed_read_and_restored_on_the_worker(self, tmp_path):
        adapter = await _make_adapter()
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            agent = RecordedAgent(store)
            creature = adapter._engine.get_creature("alice")
            slips = ("waiting_slip", "withdraw_slip", "add_slip")
            for part in ("config", "session_store", "output_router", *slips):
                setattr(creature.agent, part, getattr(agent, part))
            for body in (b"one", b"two"):
                rel = f"canvas_images/{body.decode()}/a.png"
                store.write_artifact(rel, body)
                version = new_version(
                    "p", "image", "a.png", rel, media_type="image/png"
                )
                await publish_version(agent, version)
            await agent.recorder.drain()

            async def ask(verb, **body):
                message = _msg(verb, {"creature_id": "alice", **body})
                return await adapter._dispatch(message)

            listed = await ask("list_pearls", branch_view=None)
            first = listed["pearls"][0]["versions"][0]["version_id"]
            where = {"pearl_id": "p", "version_id": first}
            assert (await ask("read_pearl_version", **where))["title"] == "a.png"
            assert await ask("read_pearl_content", **where) == {
                "content_b64": "b25l",
                "media_type": "image/png",
            }
            restored = await ask("restore_pearl", **where)
            assert len(restored["pearls"][0]["versions"]) == 3
            assert "version 2 -> version 3" in agent.waiting_slip("canvas", "p").text
            errors = [{"message": "x", "line": 1}]
            told = await ask("report_page_errors", **where, errors=errors)
            assert told == {"told": False}
        finally:
            store.close()
            await adapter._engine.shutdown()


# ── per-creature control ops ────────────────────────────────────


class TestControlOps:
    async def test_interrupt_conflict_retains_retryable_error_kind(self):
        adapter = await _make_adapter()
        try:

            async def finishing(**_):
                raise ConflictError("The previous turn is still finishing")

            adapter._engine.get_creature("alice").agent.interrupt_and_wait = finishing
            out = await adapter._dispatch(_msg("interrupt", {"creature_id": "alice"}))
            assert out["error"]["kind"] == "conflict"
            assert "still finishing" in out["error"]["message"]
        finally:
            await adapter._engine.shutdown()

    async def test_job_output_reads_from_the_cursor(self):
        adapter = await _make_adapter()
        try:
            agent, store = adapter._engine.get_creature("alice").agent, JobStore()
            agent.executor = agent.subagent_manager = SimpleNamespace(job_store=store)
            store.register(JobStatus("j", JobType.TOOL, "x", state=JobState.DONE))
            store.store_result(JobResult("j", output="0123"))
            body = {"creature_id": "alice", "job_id": "j", "after": 2}
            out = await adapter._dispatch(_msg("job_output", body))
            assert (out["output"]["text"], out["output"]["cursor"]) == ("23", 4)
            miss = await adapter._dispatch(
                _msg("job_output", {"creature_id": "alice", "job_id": "no"})
            )
            assert miss == {"output": None}
        finally:
            await adapter._engine.shutdown()


# ── per-creature chat ops ───────────────────────────────────────


class TestChatOps:

    async def test_an_edit_that_changed_nothing_is_no_success(self):
        """The page would show another branch, of an edit before it."""
        adapter = await _make_adapter()

        async def changes_nothing(_index, _content, **_how):
            return False

        adapter._engine.get_creature("alice").agent = SimpleNamespace(
            is_running=False,
            edit_and_rerun=changes_nothing,
            _turn_index=7,
            _branch_id=9,
        )
        try:
            body = {"creature_id": "alice", "msg_idx": 2, "content": "fixed"}
            out = await adapter._dispatch(_msg("edit_message", body))
            assert out["error"]["kind"] == "invalid"
        finally:
            await adapter._engine.shutdown()


# ── per-creature state ops ──────────────────────────────────────


class TestStateOps:

    async def test_list_triggers_returns_trigger_list(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            manager = TriggerManager(process_event=None)
            clock = SchedulerTrigger(daily_at="09:00")
            await manager.add(clock, trigger_id="t1", autostart=False)
            creature.agent = SimpleNamespace(is_running=False, trigger_manager=manager)
            out = await adapter._dispatch(
                _msg("list_triggers", {"creature_id": "alice"})
            )
            [row] = json.loads(json.dumps(out))["triggers"]
            assert (row["trigger_id"], row["running"]) == ("t1", False)
            assert datetime.fromisoformat(row["created_at"]).tzinfo
            assert datetime.fromtimestamp(row["next_at"]).strftime("%H:%M") == "09:00"
        finally:
            await adapter._engine.shutdown()
