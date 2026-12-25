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

import pytest

from kohakuterrarium.core.scratchpad import Scratchpad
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
from tests.helpers.packages.git_tree import Tree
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


# ── connect / disconnect ────────────────────────────────────────


class TestConnectDisconnect:
    async def test_disconnect_then_connect_round_trip(self):
        adapter = await _make_adapter()
        try:
            # alice↔bob start connected on "chat"; disconnect splits the
            # graph and the result names the affected channel.
            out = await adapter._dispatch(
                _msg(
                    "disconnect",
                    {
                        "sender_id": "alice",
                        "receiver_id": "bob",
                        "channel": "chat",
                    },
                )
            )
            assert out["result"]["delta_kind"] == "split"
            assert "chat" in out["result"]["channels"]
            # Reconnecting merges the two singleton graphs back together.
            out = await adapter._dispatch(
                _msg(
                    "connect",
                    {
                        "sender_id": "alice",
                        "receiver_id": "bob",
                        "channel": "chat",
                    },
                )
            )
            assert out["result"]["delta_kind"] == "merge"
            assert out["result"]["channel"] == "chat"
        finally:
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
    async def test_chat_history_returns_history_payload(self):
        adapter = await _make_adapter()
        try:
            adapter._engine.get_creature("alice").agent.is_processing = False
            out = await adapter._dispatch(
                _msg("chat_history", {"creature_id": "alice"})
            )
            # The op wraps the engine's chat-history view under "history".
            assert "history" in out
        finally:
            await adapter._engine.shutdown()

    async def test_chat_branches_returns_branches_payload(self):
        adapter = await _make_adapter()
        try:
            out = await adapter._dispatch(
                _msg("chat_branches", {"creature_id": "alice"})
            )
            assert "branches" in out
        finally:
            await adapter._engine.shutdown()

    @pytest.mark.parametrize("request_id", [None, "supplied-regenerate"])
    async def test_regenerate_forwards_turn_args_to_agent(self, request_id):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            calls = []

            async def _regen(
                *,
                turn_index,
                branch_view,
                request_id=None,
                on_busy="reject",
            ):
                calls.append((turn_index, branch_view, request_id))
                creature.agent._branch_execution_error = (request_id, "missing media")

            creature.agent = SimpleNamespace(
                is_running=False, regenerate_last_response=_regen
            )
            out = await adapter._dispatch(
                _msg(
                    "regenerate",
                    {
                        "creature_id": "alice",
                        "turn_index": 3,
                        "branch_view": "v",
                        "request_id": request_id,
                    },
                )
            )
            assert out["status"] == "completed"
            assert out["turn_index"] == 0
            assert out["branch_id"] == 0
            assert out["request_id"]
            # The turn/branch selectors are passed through verbatim.
            assert calls == [(3, "v", out["request_id"])]
            assert out["execution_error"] == "missing media"
            if request_id:
                assert out["request_id"] == request_id
        finally:
            await adapter._engine.shutdown()

    @pytest.mark.parametrize("request_id", [None, "supplied-edit"])
    async def test_edit_message_returns_edited_flag(self, request_id):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")

            async def _edit(msg_idx, content, **kw):
                creature.agent._branch_execution_error = (
                    kw["request_id"],
                    "missing media",
                )
                return msg_idx == 2

            creature.agent = SimpleNamespace(is_running=False, edit_and_rerun=_edit)
            out = await adapter._dispatch(
                _msg(
                    "edit_message",
                    {
                        "creature_id": "alice",
                        "msg_idx": 2,
                        "content": "fixed",
                        "request_id": request_id,
                    },
                )
            )
            assert out["status"] == "completed"
            assert out["request_id"]
            assert creature.agent._branch_execution_error == (
                out["request_id"],
                "missing media",
            )
            assert out["execution_error"] == "missing media"
            if request_id:
                assert out["request_id"] == request_id
        finally:
            await adapter._engine.shutdown()

    async def test_edit_message_failure_does_not_leak_branch_metadata(self):
        # When the agent refuses the edit (wrong target, etc.) the
        # ``edited: False`` reply must NOT carry a stale branch_id —
        # the frontend uses the truthiness of ``edited`` to decide
        # whether to promote the navigator, and a sticky branch_id
        # from a previous successful call would flip <1/1> to <2/2>
        # on a bona fide failure.
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")

            async def _edit(msg_idx, content, **kw):
                return False

            creature.agent = SimpleNamespace(
                is_running=False,
                edit_and_rerun=_edit,
                _turn_index=7,
                _branch_id=9,
            )
            out = await adapter._dispatch(
                _msg(
                    "edit_message",
                    {
                        "creature_id": "alice",
                        "msg_idx": 2,
                        "content": "fixed",
                    },
                )
            )
            assert out["error"]["kind"] == "invalid"
        finally:
            await adapter._engine.shutdown()


# ── per-creature state ops ──────────────────────────────────────


class TestStateOps:
    async def test_scratchpad_read_and_patch(self):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")

            pad = Scratchpad()
            pad.set("k", "v")
            creature.agent = SimpleNamespace(is_running=False, scratchpad=pad)
            out = await adapter._dispatch(
                _msg("get_scratchpad", {"creature_id": "alice"})
            )
            assert out == {"scratchpad": {"k": "v"}}
            patched = await adapter._dispatch(
                _msg(
                    "patch_scratchpad",
                    {"creature_id": "alice", "updates": {"k2": "v2"}},
                )
            )
            # The patch is applied and the fresh full scratchpad returned.
            assert patched["scratchpad"] == {"k": "v", "k2": "v2"}
        finally:
            await adapter._engine.shutdown()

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

    async def test_get_working_dir_and_set_working_dir(self, tmp_path):
        adapter = await _make_adapter()
        try:
            creature = adapter._engine.get_creature("alice")
            wd = {"path": "/old"}

            class _Workspace:
                def get(self):
                    return wd["path"]

                def set(self, new):
                    # set_working_dir mutates the workspace and echoes
                    # the resolved path back.
                    wd["path"] = new
                    return new

            creature.agent = SimpleNamespace(is_running=False, workspace=_Workspace())
            target = str(tmp_path)
            out = await adapter._dispatch(
                _msg(
                    "set_working_dir",
                    {"creature_id": "alice", "new_path": target},
                )
            )
            assert out == {"working_dir": target}
            # A follow-up read reflects the mutation.
            got = await adapter._dispatch(
                _msg("get_working_dir", {"creature_id": "alice"})
            )
            assert got == {"working_dir": target}
        finally:
            await adapter._engine.shutdown()

    async def test_workspace_changes_and_diff_read_the_agents_folder(self, tmp_path):
        tree = Tree(tmp_path / "project")
        tree.commit(**{"a.txt": "one\n"})
        tree.write("b.txt", "one\n")
        (tree.root / "a.txt").unlink()
        adapter = await _make_adapter()
        try:
            agent = adapter._engine.get_creature("alice").agent
            agent.executor = SimpleNamespace(_working_dir=str(tree.root))
            who = {"creature_id": "alice"}
            listed = await adapter._dispatch(_msg("workspace_changes", who))
            row = listed["files"][0]
            assert (row["path"], row["old_path"]) == ("b.txt", "a.txt")
            asked = {**who, "path": "b.txt", "old_path": "a.txt", "context": 1}
            asked["root"] = listed["root"]
            diff = await adapter._dispatch(_msg("workspace_diff", asked))
            assert (diff["status"], diff["hunks"]) == ("renamed", [])
            refused = await adapter._dispatch(
                _msg("workspace_changes", {**who, "root": str(tmp_path)})
            )
            assert refused["error"]["kind"] == "invalid"
        finally:
            await adapter._engine.shutdown()
