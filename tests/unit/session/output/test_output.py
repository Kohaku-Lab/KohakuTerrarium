"""Unit tests for :mod:`kohakuterrarium.session.output.output`."""

import asyncio
import json
import threading
import time

import pytest

from kohakuterrarium.core.agent.turn.startup_output import StartupOutput
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.output.output import (
    SessionOutput,
    _parse_detail,
    _subagent_name,
    _token_metadata,
)
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore

# ── fakes ─────────────────────────────────────────────────────────


class _FakeScratchpad:
    def to_dict(self):
        return {"k": "v"}


class _FakeSession:
    def __init__(self):
        self.scratchpad = _FakeScratchpad()


class _FakeConversation:
    def to_messages(self, *, include_metadata=False):
        message = {"role": "user", "content": "from controller"}
        if include_metadata:
            message["metadata"] = {"turn_index": 2, "branch_id": 1}
        return [message]

    def snapshot_messages(self, **kwargs):
        return self.to_messages(include_metadata=True)


class _FakeController:
    def __init__(self, last_usage=None):
        self.conversation = _FakeConversation()
        self._last_usage = last_usage or {}


class _FakeAgent:
    def __init__(
        self,
        *,
        controller=True,
        session=True,
        turn=2,
        branch=1,
        path=None,
        last_usage=None,
    ):
        self.controller = _FakeController(last_usage=last_usage) if controller else None
        self.session = _FakeSession() if session else None
        self._turn_index = turn
        self._branch_id = branch
        self._parent_branch_path = path or []


def _make(tmp_path, agent=None, *, capture_activity=True, prefix=None) -> tuple:
    store = SessionStore(str(tmp_path / "x.kohakutr"))
    out = SessionOutput(
        "alice",
        store,
        agent,
        capture_activity=capture_activity,
        event_key_prefix=prefix,
    )
    return store, out


# ── module-level helpers ─────────────────────────────────────────


class TestAssistantRounds:
    @pytest.mark.parametrize("fail_canonical", [False, True])
    async def test_completed_canonical_retires_only_its_recovery_copy(
        self, tmp_path, monkeypatch, fail_canonical
    ):
        store, out = _make(tmp_path, _FakeAgent())
        append = store.append_event

        def failing_append(namespace, event_type, data, **stamps):
            if event_type == "text_chunk" or (
                fail_canonical and event_type == "assistant_message"
            ):
                raise OSError("injected write failure")
            return append(namespace, event_type, data, **stamps)

        monkeypatch.setattr(store, "append_event", failing_append)
        partial = "discarded-pre-hook-" * 40
        try:
            await out.emit(OutputEvent(type="assistant_round_start"))
            await out.emit(OutputEvent(type="text", content=partial))
            await out.emit(
                OutputEvent(
                    type="assistant_message",
                    payload={
                        "message": {"role": "assistant", "content": "final-post-hook"}
                    },
                )
            )
            await out.drain()
            monkeypatch.setattr(store, "append_event", append)
            resumed = SessionOutput("alice", store, _FakeAgent())
            await resumed.drain()
            messages = replay_conversation(store.get_events("alice"))
            assert messages == [
                {
                    "role": "assistant",
                    "content": partial if fail_canonical else "final-post-hook",
                }
            ]
        finally:
            store.close()

    @pytest.mark.parametrize("capture_activity", [True, False])
    async def test_round_anchor_and_canonical_are_durable_detached_and_stamped(
        self, tmp_path, capture_activity
    ):
        agent = _FakeAgent(turn=2, branch=3, path=[(1, 2)])
        store, out = _make(
            tmp_path, agent, capture_activity=capture_activity, prefix="host:alice"
        )
        message = {
            "role": "assistant",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "data:image/png;base64,YQ==",
                        "provider": "token",
                    },
                },
                {"type": "text", "text": "final"},
            ],
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "echo", "arguments": "{}"},
                }
            ],
            "provider_state": {"key": ["value"]},
        }
        try:
            await out.emit(OutputEvent(type="assistant_round_start"))
            await out.emit(OutputEvent(type="text", content="streamed"))
            await out.emit(
                OutputEvent(type="assistant_message", payload={"message": message})
            )
            message["content"][1]["text"] = "mutated"
            message["provider_state"]["key"].append("mutated")
            agent._branch_id = 9
            await out.drain()
            events = store.get_events("host:alice")
            start = next(
                event for event in events if event["type"] == "assistant_round_start"
            )
            canonical = next(
                event for event in events if event["type"] == "assistant_message"
            )
            assert canonical["round_start_event_id"] == start["event_id"]
            assert canonical["message"]["content"][1]["text"] == "final"
            assert canonical["message"]["provider_state"] == {"key": ["value"]}
            assert canonical["message"]["tool_calls"][0]["id"] == "c1"
            assert canonical["turn_index"] == 2
            assert canonical["branch_id"] == 3
            assert canonical["parent_branch_path"] == [[1, 2]]
            types = [event["type"] for event in events]
            assert (
                types.index("assistant_round_start")
                < types.index("text_chunk")
                < types.index("assistant_message")
            )
        finally:
            store.close()


class TestParseDetail:
    def test_bracket_prefix(self):
        assert _parse_detail("[tool] running") == ("tool", "running")

    def test_no_brackets(self):
        assert _parse_detail("plain text") == ("unknown", "plain text")

    def test_bare_brackets(self):
        # The ``[name]`` with no trailing content falls to the second
        # branch which extracts the bare label with empty body.
        assert _parse_detail("[bare]") == ("bare", "")

    def test_nested_brackets(self):
        # Splits on the FIRST "] " — the inner ``[id]`` stays intact.
        assert _parse_detail("[name[id]] body") == ("name[id]", "body")


class TestSubagentName:
    def test_explicit(self):
        assert _subagent_name("fallback", {"subagent": "x"}) == "x"

    def test_via_subagent_name(self):
        assert _subagent_name("fallback", {"subagent_name": "y"}) == "y"

    def test_job_id_extraction(self):
        # ``agent_<name>_<seq>`` → name.
        assert _subagent_name("agent", {"job_id": "agent_critic_0"}) == "critic"

    def test_fallback_kept(self):
        assert _subagent_name("default", {}) == "default"


class TestTokenMetadata:
    async def test_basic(self):
        out = _token_metadata(
            {"prompt_tokens": 5, "completion_tokens": 3, "cached_tokens": 1}
        )
        assert out == {
            "total_tokens": 8,
            "prompt_tokens": 5,
            "completion_tokens": 3,
            "cached_tokens": 1,
        }

    def test_alias_keys(self):
        out = _token_metadata({"tokens_in": 4, "tokens_out": 2, "tokens_cached": 1})
        assert out["prompt_tokens"] == 4
        assert out["completion_tokens"] == 2
        assert out["cached_tokens"] == 1

    def test_explicit_total(self):
        out = _token_metadata(
            {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 99}
        )
        assert out["total_tokens"] == 99

    def test_cost_passthrough(self):
        out = _token_metadata({"cost_usd": 0.05})
        assert out["cost_usd"] == 0.05


# ── SessionOutput state-machine ──────────────────────────────────


class TestSessionOutputBasic:
    def test_construction(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            assert out._agent_name == "alice"
            assert out._event_key_prefix == "alice"
            assert out._capture_activity is True
            assert out._chunk_seq == 0
        finally:
            store.close()

    def test_custom_event_key_prefix(self, tmp_path):
        store, out = _make(tmp_path, prefix="host:attached:rev:0")
        try:
            assert out._event_key_prefix == "host:attached:rev:0"
        finally:
            store.close()


class TestCurrentTurnBranch:
    def test_no_agent_returns_none(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            assert out._current_turn_branch() == (None, None)
            assert out._current_parent_path() is None
        finally:
            store.close()

    def test_with_agent_returns_pair(self, tmp_path):
        agent = _FakeAgent(turn=5, branch=2, path=[(0, 1), (1, 1)])
        store, out = _make(tmp_path, agent=agent)
        try:
            assert out._current_turn_branch() == (5, 2)
            assert out._current_parent_path() == [(0, 1), (1, 1)]
        finally:
            store.close()

    def test_zero_values_treated_as_unset(self, tmp_path):
        agent = _FakeAgent(turn=0, branch=0)
        store, out = _make(tmp_path, agent=agent)
        try:
            assert out._current_turn_branch() == (None, None)
        finally:
            store.close()


# ── streaming chunks ──────────────────────────────────────────────


class TestLiveTail:
    async def test_every_output_moves_the_position_on(self, tmp_path):
        store, out = _make(tmp_path)
        quiet_store, quiet = _make(tmp_path / "quiet", capture_activity=False)
        try:
            for output in (out, quiet):
                seen = [output.position]
                await output.write_stream("text")
                seen.append(output.position)
                output.on_activity("tool_start", "[bash] ls")
                seen.append(output.position)
                output.on_activity_with_metadata("tool_done", "[bash] ok", {})
                seen.append(output.position)
                await output.emit(OutputEvent(type="custom", content="x"))
                seen.append(output.position)
                await output.on_processing_end()
                seen.append(output.position)
                assert seen == sorted(set(seen))
                await output.write_stream("")
                assert output.position == seen[-1]
        finally:
            store.close()
            quiet_store.close()

    async def test_a_replacement_output_continues_the_numbering(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.write_stream("a")
            after = SessionOutput("alice", store, None)
            await after.write_stream("b")
            assert after.position > out.position
        finally:
            store.close()

    async def test_holds_only_the_text_no_event_has_yet(self, tmp_path):
        agent = _FakeAgent()
        agent._turn_index, agent._branch_id = 3, 2
        store, out = _make(tmp_path, agent)
        try:
            await out.write_stream("so ")
            await out.write_stream("far")
            assert out.live_tail() == {
                "position": out.position,
                "text": "so far",
                "turn_index": 3,
                "branch_id": 2,
            }
            await out.on_processing_end()
            assert out.live_tail()["text"] == ""
        finally:
            store.close()


class TestStreaming:
    async def test_streamed_writes_coalesce_to_one_event(self, tmp_path):
        # UXI-02: N streaming writes are buffered and flushed as ONE
        # text_chunk at the segment boundary, not one row per write.
        store, out = _make(tmp_path)
        try:
            await out.write_stream("Hello, ")
            await out.write_stream("world")
            await out.write_stream("!")
            # Nothing is persisted until a boundary closes the segment.
            await out.drain()
            store.flush()
            assert [
                e for e in store.get_events("alice") if e["type"] == "text_chunk"
            ] == []
            await out.on_processing_end()
            await out.drain()
            store.flush()
            tcs = [e for e in store.get_events("alice") if e["type"] == "text_chunk"]
            assert len(tcs) == 1
            assert tcs[0]["content"] == "Hello, world!"
            assert tcs[0]["chunk_seq"] == 0
        finally:
            store.close()

    async def test_non_text_event_closes_the_segment_in_order(self, tmp_path):
        # A routed non-text event flushes the buffered text FIRST, so the
        # assistant text keeps its place before the tool call.
        store, out = _make(tmp_path)
        try:
            await out.write("before ")
            await out.write("tool")
            out.on_activity_with_metadata("tool_start", "[bash] x", {"job_id": "j1"})
            await out.write("after")
            await out.on_processing_end()
            await out.drain()
            store.flush()
            types = [e["type"] for e in store.get_events("alice")]
            assert types[:3] == ["text_chunk", "tool_call", "text_chunk"]
            tcs = [
                e["content"]
                for e in store.get_events("alice")
                if e["type"] == "text_chunk"
            ]
            assert tcs == ["before tool", "after"]
        finally:
            store.close()

    async def test_write_empty_dropped(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.write("")
            await out.on_processing_end()
            await out.drain()
            store.flush()
            assert [
                e for e in store.get_events("alice") if e["type"] == "text_chunk"
            ] == []
        finally:
            store.close()

    async def test_processing_start_resets_chunk_seq(self, tmp_path):
        # chunk_seq numbers segments within one response and resets each
        # processing_start.
        store, out = _make(tmp_path)
        try:
            await out.on_processing_start()
            await out.write_stream("a")
            out.on_activity_with_metadata("tool_start", "[bash] x", {})
            await out.write_stream("b")
            await out.on_processing_end()
            await out.on_processing_start()
            await out.write_stream("c")
            await out.on_processing_end()
            await out.drain()
            store.flush()
            seqs = [
                e["chunk_seq"]
                for e in store.get_events("alice")
                if e["type"] == "text_chunk"
            ]
            # First response: two segments (0, 1); second response resets (0).
            assert seqs == [0, 1, 0]
        finally:
            store.close()

    async def test_start_recovers_crashed_segment(self, tmp_path):
        # UXI-02 crash case: streamed text past the durable-slot flush gate
        # with no boundary, then the process dies. Reopening the store and
        # calling start() flushes the buffered text as one finalized event.
        crashed = "partial " + "x" * 600  # exceeds the slot flush gate
        path = str(tmp_path / "x.kohakutr")
        store = SessionStore(path)
        out = SessionOutput("alice", store, None)
        await out.write_stream(crashed)
        store.close()  # simulate shutdown mid-stream

        store2 = SessionStore(path)
        out2 = SessionOutput("alice", store2, None)
        try:
            await out2.start()
            await out2.drain()
            store2.flush()
            tcs = [e for e in store2.get_events("alice") if e["type"] == "text_chunk"]
            assert len(tcs) == 1
            assert tcs[0]["content"] == crashed
            assert tcs[0]["finalize"] == "recovered"
        finally:
            store2.close()

    async def test_recovery_fires_without_start_being_called(self, tmp_path):
        # start() is not wired for secondary outputs in production, so the
        # recovery must also fire on the first real activity after resume.
        orphaned = "orphaned " + "y" * 600  # exceeds the slot flush gate
        path = str(tmp_path / "x.kohakutr")
        store = SessionStore(path)
        out = SessionOutput("alice", store, None)
        await out.write_stream(orphaned)
        store.close()

        store2 = SessionStore(path)
        out2 = SessionOutput("alice", store2, None)
        try:
            await out2.on_processing_start()  # start() intentionally skipped
            await out2.write_stream("fresh turn")
            await out2.on_processing_end()
            await out2.drain()
            store2.flush()
            tcs = [
                (e["content"], e.get("finalize"))
                for e in store2.get_events("alice")
                if e["type"] == "text_chunk"
            ]
            assert (orphaned, "recovered") in tcs
            assert ("fresh turn", None) in tcs
        finally:
            store2.close()

    async def test_crash_recovery_at_construction_attributes_to_interrupted_turn(
        self, tmp_path, monkeypatch
    ):
        # UXI-02: a crashed segment is recovered when the sink is built on
        # resume (so a view-only resume shows it, no new turn needed), and
        # is stamped from the interrupted turn — not the resumed agent's
        # already-advanced current turn.
        path = str(tmp_path / "x.kohakutr")
        agent1 = _FakeAgent(turn=2, branch=1)
        store = SessionStore(path)
        out = SessionOutput("alice", store, agent1)
        await out.on_processing_start()  # processing_start at turn 2
        await out.write_stream("crashed " + "x" * 600)  # past the slot gate
        store.close()  # crash mid-stream

        # Resume: the agent has advanced to a new turn (3).
        agent2 = _FakeAgent(turn=3, branch=1)
        store2 = SessionStore(path)
        # Constructing the sink is what triggers recovery (no start needed).
        # The interrupted turn is looked up from the end of the log.
        whole_reads = []
        with monkeypatch.context() as m:
            m.setattr(store2, "get_events", whole_reads.append)
            out2 = SessionOutput("alice", store2, agent2)
        assert whole_reads == []
        try:
            await out2.drain()
            store2.flush()
            events = store2.get_events("alice")
            tcs = [e for e in events if e["type"] == "text_chunk"]
            assert len(tcs) == 1
            assert tcs[0]["content"] == "crashed " + "x" * 600
            assert tcs[0]["finalize"] == "recovered"
            # Interrupted turn (2), NOT the resumed agent's live turn (3).
            assert tcs[0]["turn_index"] == 2
            assert tcs[0]["branch_id"] == 1
            # Recovered at construction — no new turn / processing event needed.
            assert not any(e.get("turn_index") == 3 for e in events)
        finally:
            store2.close()

    async def test_text_of_a_crashed_startup_turn_is_recovered_outside_turns(
        self, tmp_path
    ):
        path = str(tmp_path / "x.kohakutr")
        agent = _FakeAgent(turn=2, branch=1)
        store = SessionStore(path)
        out = SessionOutput("alice", store, agent)
        await out.on_processing_start()
        await out.write_stream("answer")
        await out.on_processing_end()
        agent._startup_output = StartupOutput()
        agent._startup_output.begin_turn(
            [EventEnvelope(TriggerEvent(type=EventType.STARTUP))]
        )
        await out.on_processing_start()
        await out.write_stream("crashed " + "x" * 600)
        store.close()

        store2 = SessionStore(path)
        try:
            await SessionOutput("alice", store2, _FakeAgent(turn=2, branch=1)).drain()
            store2.flush()
            places = [
                (e["content"][:7], e.get("turn_index"), e.get("branch_id"))
                for e in store2.get_events("alice")
                if e["type"] == "text_chunk"
            ]
            assert places == [("answer", 2, 1), ("crashed", None, None)]
        finally:
            store2.close()

    async def test_short_segment_below_gate_still_flushes_at_boundary(self, tmp_path):
        # A short segment never trips the durable-slot gate, but the
        # boundary flush still emits it from the in-memory buffer.
        store, out = _make(tmp_path)
        try:
            await out.write_stream("tiny")
            await out.on_processing_end()
            await out.drain()
            store.flush()
            tcs = [e for e in store.get_events("alice") if e["type"] == "text_chunk"]
            assert [e["content"] for e in tcs] == ["tiny"]
        finally:
            store.close()


# ── processing lifecycle ─────────────────────────────────────────


class TestProcessingLifecycle:
    async def test_start_event(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            store.meta["last_active"] = "2020-01-01T00:00:00+00:00"
            await out.on_processing_start()
            await out.drain()
            store.flush()
            evts = store.get_events("alice")
            assert any(e["type"] == "processing_start" for e in evts)
            # The list of saved sessions puts the one used last on top.
            assert store.load_meta()["last_active"] > "2021"
        finally:
            store.close()

    async def test_end_saves_snapshot_using_controller(self, tmp_path):
        agent = _FakeAgent()
        store, out = _make(tmp_path, agent=agent)
        try:
            await out.on_processing_end()
            # Snapshot from controller conversation, with turn metadata
            # preserved (snapshots are the allowed metadata carrier, so
            # resume does not have to backfill an "always legacy" snapshot).
            snap = store.load_conversation("alice")
            assert snap == [
                {
                    "role": "user",
                    "content": "from controller",
                    "metadata": {"turn_index": 2, "branch_id": 1},
                }
            ]
        finally:
            store.close()

    async def test_end_tags_snapshot_branch_only_when_valid(self, tmp_path):
        # A tag with an invalid branch_id would be ignored by
        # snapshot_mismatches_branch (treated as "no tag" -> trust), silently
        # disabling mismatch detection — so it must not be persisted.
        for i, (turn, branch) in enumerate(((2, 1), (2, None), (0, 1), (None, None))):
            agent = _FakeAgent(turn=turn, branch=branch)
            store, out = _make(tmp_path / f"iter{i}", agent=agent)
            try:
                await out.on_processing_end()
                tag = store.state.get("alice:snapshot_branch")
                if turn == 2 and branch == 1:
                    assert tag is not None and tag["branch_id"] == 1
                else:
                    assert tag is None
            finally:
                store.close()

    async def test_end_clears_stale_branch_tag_when_agent_branch_invalid(
        self, tmp_path
    ):
        # The snapshot is rewritten every on_processing_end, so a stale tag
        # from a prior run would point at a branch that no longer matches.
        # When the current agent's branch state is invalid, the tag must be
        # cleared — not left behind.
        store, out = _make(tmp_path, agent=_FakeAgent(turn=2, branch=1))
        try:
            await out.on_processing_end()
            assert store.state.get("alice:snapshot_branch") is not None
        finally:
            store.close()
        # Same store, but now the agent has no valid branch state.
        store2, out2 = _make(tmp_path, agent=_FakeAgent(turn=0, branch=1))
        try:
            await out2.on_processing_end()
            assert store2.state.get("alice:snapshot_branch") is None
        finally:
            store2.close()

    async def test_end_does_not_overwrite_cumulative_token_state(self, tmp_path):
        # UXI-03: _handle_token_usage owns the cumulative token_usage slot.
        # on_processing_end must NOT clobber those running totals with the
        # controller's last per-call usage (which lacks total_* keys, so
        # resume restored ~zero).
        agent = _FakeAgent(last_usage={"prompt_tokens": 7, "completion_tokens": 3})
        store, out = _make(tmp_path, agent=agent)
        try:
            out.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {"prompt_tokens": 100, "completion_tokens": 40, "cached_tokens": 5},
            )
            await out.on_processing_end()
            usage = store.state.get("alice:token_usage")
            # Cumulative totals survive; not replaced by the 7/3 last-call.
            assert usage["total_input_tokens"] == 100
            assert usage["total_output_tokens"] == 40
            assert usage["total_cached_tokens"] == 5
        finally:
            store.close()

    async def test_end_no_agent_falls_back_to_replay(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            # Append a stream so replay has something to rebuild.
            await out.write_stream("hello")
            await out.on_processing_end()
            snap = store.load_conversation("alice")
            assert snap == [{"role": "assistant", "content": "hello"}]
        finally:
            store.close()

    async def test_end_fallback_replay_snapshot_carries_metadata(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            # No agent/controller: the fallback replay must still attach turn
            # metadata, matching the controller path (to_messages with
            # include_metadata=True) so resume never backfills this snapshot.
            store.append_event(
                "alice",
                "user_message",
                {"content": "U1"},
                turn_index=1,
                branch_id=1,
            )
            await out.on_processing_end()
            snap = store.load_conversation("alice")
            assert snap == [
                {
                    "role": "user",
                    "content": "U1",
                    "metadata": {"event_id": 1, "turn_index": 1, "branch_id": 1},
                }
            ]
        finally:
            store.close()


# ── start() restores token totals ─────────────────────────────────


class TestStart:
    async def test_restores_totals(self, tmp_path):
        store = SessionStore(str(tmp_path / "x.kohakutr"))
        try:
            store.state["alice:token_usage"] = {
                "total_input_tokens": 100,
                "total_output_tokens": 50,
                "total_cached_tokens": 5,
            }
            out = SessionOutput("alice", store, None)
            await out.start()
            assert out._total_input_tokens == 100
            assert out._total_output_tokens == 50
            assert out._total_cached_tokens == 5
        finally:
            store.close()

    async def test_no_state_no_crash(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.start()
            assert out._total_input_tokens == 0
        finally:
            store.close()

    async def test_stop_with_empty_buffer_writes_no_event(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.stop()
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()

    async def test_flush_with_empty_buffer_writes_no_event(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.flush()
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()


# ── activity handlers ─────────────────────────────────────────────


class TestActivityHandlers:
    async def test_capture_disabled_returns_early(self, tmp_path):
        store, out = _make(tmp_path, capture_activity=False)
        try:
            out.on_activity("tool_start", "[bash] cmd")
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()

    async def test_tool_start(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "tool_start", "[bash] running", {"job_id": "j1", "args": {"x": 1}}
            )
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "tool_call"]
            assert len(evts) == 1
            assert evts[0]["name"] == "bash"
            assert evts[0]["call_id"] == "j1"
            assert evts[0]["args"] == {"x": 1}
        finally:
            store.close()

    async def test_tool_start_persists_identity_independently_of_display(
        self, tmp_path
    ):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "tool_start",
                "[unrelated[abc123]] running",
                {
                    "job_id": "web_search_abc123ff",
                    "tool_name": "web_search",
                    "tool_call_id": "call_provider",
                    "tool_call_arguments": '{"_option":true}',
                    "args": {},
                },
            )
            await out.drain()
            event = next(
                e for e in store.get_events("alice") if e["type"] == "tool_call"
            )
            assert event["name"] == "web_search"
            assert event["call_id"] == "web_search_abc123ff"
            assert event["tool_call_id"] == "call_provider"
            assert event["tool_call_arguments"] == '{"_option":true}'
        finally:
            store.close()

    async def test_tool_done(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "tool_done",
                "[bash] done",
                {
                    "job_id": "j1",
                    "result": "ok",
                    "tool_metadata": {"backend": "deepseek"},
                },
            )
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "tool_result"]
            assert len(evts) == 1
            assert evts[0]["exit_code"] == 0
            assert evts[0]["output"] == "ok"
            assert evts[0]["tool_metadata"] == {"backend": "deepseek"}
        finally:
            store.close()

    async def test_tool_done_preserves_structured_media_output(self, tmp_path):
        store, out = _make(tmp_path)
        result = [
            {
                "type": "file",
                "file": {
                    "path": "/api/sessions/s1/artifacts/generated_videos/x.mp4",
                    "mime": "video/mp4",
                },
            }
        ]
        try:
            out.on_activity_with_metadata(
                "tool_done",
                "[video_gen] done",
                {"job_id": "j1", "result": result},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "tool_result"
            )
            assert evt["output"] == result
        finally:
            store.close()

    async def test_tool_done_preserves_explicit_exit_code(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "tool_done",
                "[bash] exit=2",
                {"job_id": "j1", "result": "bad", "exit_code": 2},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "tool_result"
            )
            assert evt["exit_code"] == 2
        finally:
            store.close()

    async def test_tool_error(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "tool_error",
                "[bash] failed",
                {
                    "job_id": "j1",
                    "error": "boom",
                    "interrupted": True,
                    "exit_code": 2,
                    "output": "bad output",
                },
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "tool_result"
            )
            assert evt["exit_code"] == 2
            assert evt["interrupted"] is True
            assert evt["error"] == "boom"
            assert evt["output"] == "bad output"
        finally:
            store.close()

    async def test_subagent_start_then_done(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "subagent_start",
                "[explore] task",
                {
                    "job_id": "j1",
                    "task": "find x",
                    "llm_name": "openai/worker",
                    "model": "gpt-worker",
                },
            )
            out.on_activity_with_metadata(
                "subagent_done",
                "[explore] done",
                {"job_id": "j1", "result": "found", "turns": 1, "duration": 0.5},
            )
            await out.drain()
            store.flush()
            evts = store.get_events("alice")
            call = next(e for e in evts if e["type"] == "subagent_call")
            assert call["name"] == "explore"
            assert call["llm_name"] == "openai/worker"
            assert call["model"] == "gpt-worker"
            result = next(e for e in evts if e["type"] == "subagent_result")
            assert result["llm_name"] == "openai/worker"
            assert result["model"] == "gpt-worker"
            # SubAgent conversation persisted.
            await out.drain()
            convo = store.load_subagent_conversation("alice", "explore", 0)
            assert convo is not None
            parsed = json.loads(convo)
            assert parsed[0]["role"] == "user"
            assert parsed[1]["content"] == "found"
            await out.drain()
            assert store.load_subagent_meta("alice", "explore", 0)["job_id"] == "j1"
        finally:
            store.close()

    async def test_subagent_done_does_not_duplicate_exact_managed_run(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            store.save_subagent(
                "alice",
                "explore",
                0,
                {
                    "job_id": "agent_explore_abc12345",
                    "task": "find x",
                    "success": True,
                },
                conv_json='{"messages":[{"role":"assistant","content":"full"}]}',
            )
            out.on_activity_with_metadata(
                "subagent_start",
                "[explore] task",
                {
                    "job_id": "agent_explore_abc12345",
                    "task": "find x",
                    "subagent": "explore",
                },
            )
            out.on_activity_with_metadata(
                "subagent_done",
                "[explore] done",
                {
                    "job_id": "agent_explore_abc12345",
                    "result": "found",
                    "subagent": "explore",
                },
            )

            await out.drain()
            runs = store.list_subagent_runs(parent="alice", name="explore")
            assert [(row["run"], row["job_id"]) for row in runs] == [
                (0, "agent_explore_abc12345")
            ]
            await out.drain()
            assert store.load_subagent_conversation("alice", "explore", 0).endswith(
                '"full"}]}'
            )
        finally:
            store.close()

    async def test_subagent_start_uses_metadata_name_over_job_label(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "subagent_start",
                "[agent_explore[abc12345]] task",
                {"job_id": "agent_explore_abc12345", "subagent": "explore"},
            )
            await out.drain()
            store.flush()
            call = next(
                e for e in store.get_events("alice") if e["type"] == "subagent_call"
            )
            assert call["name"] == "explore"
        finally:
            store.close()

    async def test_subagent_error(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "subagent_start",
                "[critic] task",
                {"job_id": "j2", "task": "review"},
            )
            out.on_activity_with_metadata(
                "subagent_error",
                "[critic] failed",
                {"job_id": "j2", "error": "boom", "result": "nope"},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "subagent_result"
            )
            assert evt["success"] is False
            assert evt["error"] == "boom"
        finally:
            store.close()

    async def test_subagent_token_update(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "subagent_token_update",
                "[plan] tokens",
                {
                    "job_id": "j1",
                    "subagent": "plan",
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                },
            )
            await out.drain()
            store.flush()
            evt = next(
                e
                for e in store.get_events("alice")
                if e["type"] == "subagent_token_usage"
            )
            assert evt["prompt_tokens"] == 10
        finally:
            store.close()

    async def test_subagent_tool_dispatch(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "subagent_tool_call",
                "[plan] using",
                {"subagent": "plan", "tool": "bash"},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "subagent_tool"
            )
            assert evt["activity"] == "tool_call"
        finally:
            store.close()

    async def test_token_usage_accumulates(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {"prompt_tokens": 5, "completion_tokens": 3, "cached_tokens": 1},
            )
            out.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {"prompt_tokens": 2, "completion_tokens": 1},
            )
            assert out._total_input_tokens == 7
            assert out._total_output_tokens == 4
            assert out._total_cached_tokens == 1
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "token_usage"]
            assert len(evts) == 2
        finally:
            store.close()

    async def test_own_namespace_persists_frame_totals(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {
                    "prompt_tokens": 5,
                    "completion_tokens": 3,
                    "cost_usd": 0.1,
                    "totals": {
                        "prompt": 905,
                        "completion": 103,
                        "cached": 9,
                        **no_cost(),
                        "cost_usd": 1.5,
                    },
                    "context_tokens": 5,
                },
            )
            await out.drain()
            assert store.state.get("alice:token_usage") == {
                "total_input_tokens": 905,
                "total_output_tokens": 103,
                "total_cached_tokens": 9,
                "last_prompt_tokens": 5,
                **no_cost(),
                "cost_usd": 1.5,
            }
            [event] = store.get_events("alice")
            assert event["cost_usd"] == 0.1
        finally:
            store.close()

    async def test_attached_namespace_counts_its_own_totals(self, tmp_path):
        store, out = _make(tmp_path, prefix="host:attached:1")
        try:
            out.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {
                    "prompt_tokens": 5,
                    "completion_tokens": 3,
                    "cost_usd": 0.1,
                    "totals": {"prompt": 905, "completion": 103, "cost_usd": 1.5},
                },
            )
            assert out._total_input_tokens == 5
            assert out._total_output_tokens == 3
            assert out._total_cost["cost_usd"] == 0.1
        finally:
            store.close()

    async def test_compaction_and_clear_zero_persisted_context(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "token_usage", "[llm]", {"prompt_tokens": 7000, "completion_tokens": 9}
            )
            out.on_activity_with_metadata(
                "compact_complete", "[compact]", {"round": 1, "context_tokens": 0}
            )
            await out.drain()
            slot = store.state.get("alice:token_usage")
            assert slot["last_prompt_tokens"] == 0
            assert slot["total_input_tokens"] == 7000
            out.on_activity_with_metadata(
                "token_usage", "[llm]", {"prompt_tokens": 300, "completion_tokens": 1}
            )
            out.on_activity_with_metadata(
                "context_cleared",
                "[clear]",
                {"messages_cleared": 4, "context_tokens": 0},
            )
            await out.drain()
            slot = store.state.get("alice:token_usage")
            assert slot["last_prompt_tokens"] == 0
            assert slot["total_input_tokens"] == 7300
        finally:
            store.close()

    async def test_compact_complete_without_context_keeps_slot(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "token_usage", "[llm]", {"prompt_tokens": 70, "completion_tokens": 1}
            )
            out.on_activity_with_metadata("compact_complete", "[compact]", {"round": 1})
            await out.drain()
            assert store.state.get("alice:token_usage")["last_prompt_tokens"] == 70
        finally:
            store.close()

    async def test_compact_events(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata("compact_start", "", {"round": 1})
            out.on_activity_with_metadata(
                "compact_complete",
                "",
                {"round": 1, "summary": "s", "messages_compacted": 5},
            )
            await out.drain()
            store.flush()
            types = [e["type"] for e in store.get_events("alice")]
            assert "compact_start" in types
            assert "compact_complete" in types
        finally:
            store.close()

    async def test_trigger_fired(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "trigger_fired",
                "[trig]",
                {"trigger_id": "t1", "channel": "ch", "sender": "s"},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "trigger_fired"
            )
            assert evt["trigger_id"] == "t1"
        finally:
            store.close()

    async def test_background_result_records_every_delivered_label(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            labels = ["bash[6ebd80]", "read[fbce44]"]
            out.on_activity_with_metadata(
                "background_result",
                "",
                {"job_id": "bash_6ebd80", "labels": labels, "label": ", ".join(labels)},
            )
            await out.drain()
            store.flush()
            [event] = [
                e for e in store.get_events("alice") if e["type"] == "background_result"
            ]
            assert event["labels"] == labels
            assert event["label"] == "bash[6ebd80], read[fbce44]"
        finally:
            store.close()

    async def test_unknown_activity_recorded_as_prefixed(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata("what_is_this", "[name] x", {"k": 1})
            # What waits is live state and no part of the log.
            out.on_activity_with_metadata("event_queue", "", {"waiting": [{"id": 1}]})
            await out.drain()
            store.flush()
            types = [e["type"] for e in store.get_events("alice")]
            # Falls through to ``activity:<type>``.
            assert "activity:what_is_this" in types
            assert not [name for name in types if "event_queue" in name]
        finally:
            store.close()

    async def test_assistant_reasoning_recorded_as_clean_event(self, tmp_path):
        store, out = _make(tmp_path, _FakeAgent(turn=2, branch=1))
        try:
            out.on_activity_with_metadata(
                "assistant_reasoning",
                "turn 2 assistant reasoning",
                {
                    "reasoning_content": "think",
                    "_kt_assistant_segments": [
                        {
                            "type": "reasoning",
                            "source": "reasoning_content",
                            "text": "think",
                        },
                        {"type": "text", "text": "answer"},
                    ],
                },
            )
            await out.drain()
            store.flush()
            evt = next(
                e
                for e in store.get_events("alice")
                if e["type"] == "assistant_reasoning"
            )
            assert evt["reasoning_content"] == "think"
            assert evt["_kt_assistant_segments"][0]["text"] == "think"
            assert evt["turn_index"] == 2
            assert evt["branch_id"] == 1
        finally:
            store.close()

    async def test_context_cleared(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "context_cleared", "", {"messages_cleared": 10}
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "context_cleared"
            )
            assert evt["messages_cleared"] == 10
        finally:
            store.close()

    async def test_processing_error(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "processing_error", "boom", {"error_type": "RuntimeError"}
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "processing_error"
            )
            assert evt["error_type"] == "RuntimeError"
            assert "stopped" not in evt and "stop_parts" not in evt
        finally:
            store.close()

    async def test_processing_complete(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "processing_complete",
                "",
                {"trigger_channel": "c", "output_preview": "p"},
            )
            await out.drain()
            store.flush()
            evt = next(
                e
                for e in store.get_events("alice")
                if e["type"] == "processing_complete"
            )
            assert evt["trigger_channel"] == "c"
        finally:
            store.close()


class TestWaveBHandlers:
    async def test_tool_wait(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "tool_wait", "", {"tool": "bash", "wait_ms": 50}
            )
            await out.drain()
            store.flush()
            evt = next(e for e in store.get_events("alice") if e["type"] == "tool_wait")
            assert evt["wait_ms"] == 50
        finally:
            store.close()

    async def test_compact_decision(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "compact_decision",
                "",
                {"reason": "threshold", "skipped": True},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "compact_decision"
            )
            assert evt["skipped"] is True
        finally:
            store.close()

    async def test_turn_token_usage_saves_rollup(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "turn_token_usage",
                "",
                {
                    "turn_index": 1,
                    "prompt_tokens": 5,
                    "completion_tokens": 6,
                    "cached_tokens": 1,
                    "total_tokens": 11,
                },
            )
            await out.drain()
            store.flush()
            evts = [
                e for e in store.get_events("alice") if e["type"] == "turn_token_usage"
            ]
            assert len(evts) == 1
            assert "reasoning_tokens" not in evts[0]
            rollup = store.get_turn_rollup("alice", 1)
            assert rollup["tokens_in"] == 5
            assert rollup["tokens_out"] == 6
        finally:
            store.close()

    async def test_token_events_keep_reported_reasoning_tokens(self, tmp_path):
        store, out = _make(tmp_path)
        usage = {
            "prompt_tokens": 5,
            "completion_tokens": 6,
            "cached_tokens": 1,
            "total_tokens": 11,
            "reasoning_tokens": 4,
        }
        try:
            out.on_activity_with_metadata("token_usage", "", usage)
            out.on_activity_with_metadata(
                "turn_token_usage", "", {"turn_index": 1, **usage}
            )
            await out.drain()
            store.flush()
            by_type = {e["type"]: e for e in store.get_events("alice")}
            assert by_type["token_usage"]["reasoning_tokens"] == 4
            assert by_type["turn_token_usage"]["reasoning_tokens"] == 4
        finally:
            store.close()

    async def test_plugin_hook_timings_are_one_record_a_turn(self, tmp_path):
        store, out = _make(tmp_path)

        def call(hook, ms, plugin="p", blocked=False):
            out.on_activity_with_metadata(
                "plugin_hook_timing",
                "[name]",
                {"hook": hook, "plugin": plugin, "duration_ms": ms, "blocked": blocked},
            )

        def timings():
            store.flush()
            return [
                e
                for e in store.get_events("alice")
                if e["type"] in ("plugin_hook_timing", "processing_end")
            ]

        try:
            call("on_agent_start", 1)
            await out.on_processing_start()
            call("pre_tool_execute", 2)
            call("pre_tool_execute", 5)
            call("on_event", 0.5, plugin="q")
            await out.drain()
            assert timings() == []
            call("pre_tool_execute", 9, blocked=True)
            await out.on_processing_end()
            blocked, summed, ended = timings()
            assert (blocked["hook"], blocked["duration_ms"]) == ("pre_tool_execute", 9)
            assert blocked["blocked"] is True
            assert ended["type"] == "processing_end"
            rows = {(r["plugin"], r["hook"]): r for r in summed["hooks"]}
            assert rows["p", "pre_tool_execute"] == {
                "plugin": "p",
                "hook": "pre_tool_execute",
                "count": 2,
                "total_ms": 7,
                "longest_ms": 5,
            }
            assert rows["q", "on_event"]["count"] == 1
            assert summed["duration_ms"] == 8.5
            call("on_agent_stop", 3)
            await out.stop()
            assert timings()[-1]["hooks"][0]["hook"] == "on_agent_stop"
            assert len(timings()) == 4
        finally:
            store.close()

    async def test_the_hooks_of_a_start_are_recorded_when_it_is_over(self, tmp_path):
        store, out = _make(tmp_path, _FakeAgent())
        try:
            out.on_activity_with_metadata(
                "plugin_hook_timing",
                "",
                {"hook": "on_agent_start", "plugin": "p", "duration_ms": 1},
            )
            out.on_activity_with_metadata("session_info", "s", {"model": "m"})
            await out.on_processing_start()
            await out.drain()
            store.flush()
            assert [e["type"] for e in store.get_events("alice")] == [
                "plugin_hook_timing",
                "activity:session_info",
                "processing_start",
            ]
        finally:
            store.close()

    async def test_hook_timings_keep_the_turn_they_were_taken_in(self, tmp_path):
        agent = _FakeAgent()
        store, out = _make(tmp_path, agent)
        try:
            for turn, hook in ((None, "on_load"), (1, "on_event"), (1, "on_turn_end")):
                agent._turn_index, agent._branch_id = turn, 1
                if hook == "on_turn_end":
                    await out.on_processing_start()
                out.on_activity_with_metadata(
                    "plugin_hook_timing",
                    "",
                    {"hook": hook, "plugin": "p", "duration_ms": 1},
                )
            await out.on_processing_end()
            store.flush()
            found = [
                (e.get("turn_index"), [r["hook"] for r in e["hooks"]])
                for e in store.get_events("alice")
                if e["type"] == "plugin_hook_timing"
            ]
            assert found == [(None, ["on_load"]), (1, ["on_event", "on_turn_end"])]
        finally:
            store.close()

    async def test_cache_stats(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "cache_stats", "", {"cache_write": 100, "cache_read": 50}
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "cache_stats"
            )
            assert evt["cache_write"] == 100
        finally:
            store.close()

    async def test_scratchpad_write(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_activity_with_metadata(
                "scratchpad_write",
                "[key1]",
                {"key": "k", "action": "set", "size_bytes": 8},
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "scratchpad_write"
            )
            assert evt["action"] == "set"
        finally:
            store.close()


# ── assistant_image ───────────────────────────────────────────────


class TestAssistantImage:
    async def test_basic(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_assistant_image("url-1")
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "assistant_image"
            )
            assert evt["url"] == "url-1"
            assert evt["detail"] == "auto"
        finally:
            store.close()

    async def test_with_optional_fields(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            out.on_assistant_image(
                "url",
                detail="high",
                source_type="gen",
                source_name="dall-e",
                revised_prompt="r",
            )
            await out.drain()
            store.flush()
            evt = next(
                e for e in store.get_events("alice") if e["type"] == "assistant_image"
            )
            assert evt["source_type"] == "gen"
            assert evt["source_name"] == "dall-e"
            assert evt["revised_prompt"] == "r"
        finally:
            store.close()


# ── emit() native event consumer ─────────────────────────────────


class TestEmitMatch:
    async def test_text_event(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.emit(OutputEvent(type="text", content="hi"))
            # Buffered until the segment boundary.
            await out.emit(OutputEvent(type="processing_end", content=""))
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "text_chunk"]
            assert evts[0]["content"] == "hi"
        finally:
            store.close()

    async def test_processing_start_end(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.emit(OutputEvent(type="processing_start", content=""))
            await out.emit(OutputEvent(type="processing_end", content=""))
            await out.drain()
            store.flush()
            types = [e["type"] for e in store.get_events("alice")]
            assert "processing_start" in types
            assert "processing_end" in types
        finally:
            store.close()

    async def test_user_input_skipped(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.emit(OutputEvent(type="user_input", content="ignored"))
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()

    async def test_resume_batch_skipped(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.emit(OutputEvent(type="resume_batch", content=""))
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()

    async def test_assistant_image_event(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.emit(
                OutputEvent(
                    type="assistant_image",
                    content="",
                    payload={"url": "u"},
                )
            )
            await out.drain()
            store.flush()
            evts = [
                e for e in store.get_events("alice") if e["type"] == "assistant_image"
            ]
            assert evts[0]["url"] == "u"
        finally:
            store.close()

    async def test_interactive_lifecycle_records_widget_events(self, tmp_path):
        store, out = _make(tmp_path)
        router = OutputRouter(out)
        try:
            task = asyncio.create_task(
                router.emit_and_wait(
                    OutputEvent(
                        type="confirm",
                        id="confirm-1",
                        interactive=True,
                        payload={"prompt": "Continue?"},
                    )
                )
            )
            await asyncio.sleep(0)
            router.submit_reply(
                UIReply(event_id="confirm-1", action_id="yes", values={"why": "ready"})
            )
            await task
            await router.emit(OutputEvent(type="progress", id="p1", payload={"v": 1}))
            await router.emit(
                OutputEvent(type="progress", update_target="p1", payload={"v": 2})
            )
            await router.emit(
                OutputEvent(type="ui_supersede", payload={"event_id": "p1"})
            )
            await out.drain()
            store.flush()

            events = store.get_events("alice")
            (prompt,) = [e for e in events if e["type"] == "widget"]
            (terminal,) = [e for e in events if e["type"] == "widget_close"]
            assert prompt["widget_id"] == "confirm-1"
            assert prompt["renderer"] == "kt.confirm" and prompt["interactive"] is True
            assert prompt["spec"] == {"prompt": "Continue?"}
            assert terminal["widget_id"] == "confirm-1"
            assert terminal["reason"] == "replied" and terminal["action_id"] == "yes"
            assert terminal["values"] == {"why": "ready"}
            assert not [e for e in events if e["type"] == "widget_update"]
        finally:
            store.close()

    async def test_fallback_to_activity(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            await out.emit(
                OutputEvent(
                    type="tool_start",
                    content="[bash] x",
                    payload={"job_id": "j1"},
                )
            )
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "tool_call"]
            assert len(evts) == 1
        finally:
            store.close()

    async def test_capture_disabled_skips_activity(self, tmp_path):
        store, out = _make(tmp_path, capture_activity=False)
        try:
            await out.emit(OutputEvent(type="tool_start", content="[bash]", payload={}))
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()


# -- _current_parent_path defensive shapes ------------------------


class TestCurrentParentPath:
    def test_no_agent_returns_none(self, tmp_path):
        store, out = _make(tmp_path, agent=None)
        try:
            assert out._current_parent_path() is None
        finally:
            store.close()

    def test_non_list_branch_path_returns_none(self, tmp_path):
        # An agent whose _parent_branch_path is not a list (corrupt /
        # uninitialised) yields None rather than crashing.
        agent = _FakeAgent()
        agent._parent_branch_path = "not-a-list"
        store, out = _make(tmp_path, agent=agent)
        try:
            assert out._current_parent_path() is None
        finally:
            store.close()

    def test_list_branch_path_returned_as_tuples(self, tmp_path):
        agent = _FakeAgent(path=[[1, 1], [2, 1]])
        store, out = _make(tmp_path, agent=agent)
        try:
            assert out._current_parent_path() == [(1, 1), (2, 1)]
        finally:
            store.close()


# -- start() token-usage restore defensive path -------------------


class TestStartTokenRestore:
    async def test_restores_cumulative_totals(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            store.state["alice:token_usage"] = {
                "total_input_tokens": 100,
                "total_output_tokens": 40,
                "total_cached_tokens": 10,
            }
            await out.drain()
            store.flush()
            await out.start()
            assert out._total_input_tokens == 100
            assert out._total_output_tokens == 40
            assert out._total_cached_tokens == 10
        finally:
            store.close()

    async def test_corrupt_state_get_swallowed(self, tmp_path, monkeypatch):
        # If state.get raises (TypeError / KeyError), start() swallows it
        # and leaves the counters at their zero defaults.
        store, out = _make(tmp_path)
        try:

            def _boom(key, default=None):
                raise TypeError("state backend down")

            monkeypatch.setattr(store.state, "get", _boom)
            await out.start()
            assert out._total_input_tokens == 0
        finally:
            store.close()

    async def test_totals_restored_before_first_accumulate_without_start(
        self, tmp_path
    ):
        # UXI-03: resume must CONTINUE the running total. start() is never
        # called on secondary outputs in prod, so the restore is lazy —
        # the first token_usage seeds from the persisted slot instead of
        # overwriting it with this run's tokens.
        path = str(tmp_path / "x.kohakutr")
        store = SessionStore(path)
        out = SessionOutput("alice", store, None)
        for _ in range(20):
            out.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {"prompt_tokens": 500, "completion_tokens": 100, "cached_tokens": 5},
            )
        assert out._total_input_tokens == 10000
        store.close()

        store2 = SessionStore(path)
        out2 = SessionOutput("alice", store2, None)
        try:
            # No start() — mirrors the live secondary-output path.
            out2.on_activity_with_metadata(
                "token_usage",
                "[llm]",
                {"prompt_tokens": 500, "completion_tokens": 100, "cached_tokens": 5},
            )
            assert out2._total_input_tokens == 10500
            assert out2._total_output_tokens == 2100
            await out2.drain()
            usage = store2.state.get("alice:token_usage")
            assert usage["total_input_tokens"] == 10500
        finally:
            store2.close()


# -- _token_metadata defensive total coercion ---------------------


class TestTokenMetadataDefensive:
    def test_unparseable_prompt_falls_back_to_zero_total(self):
        # A prompt value that can't be int()-ed and no explicit total →
        # total defensively coerces to 0 rather than raising.
        out = _token_metadata({"prompt_tokens": ["bad"], "completion_tokens": 2})
        assert out["total_tokens"] == 0


# -- _record defensive append failure -----------------------------


class TestRecordDefensive:
    def test_append_event_failure_is_swallowed(self, tmp_path):
        # If the underlying store.append_event raises, _record logs and
        # swallows it — the SessionOutput keeps working.
        store, out = _make(tmp_path)
        try:

            def _boom(*a, **kw):
                raise RuntimeError("append exploded")

            store.append_event = _boom
            # Must not raise.
            out._record("some_event", {"k": "v"})
        finally:
            store.close()


# -- on_activity / on_activity_with_metadata gating ---------------


class TestActivityMethods:
    async def test_on_activity_records_when_capture_enabled(self, tmp_path):
        store, out = _make(tmp_path, capture_activity=True)
        try:
            out.on_activity("custom_step", "[stepname] did a thing")
            await out.drain()
            store.flush()
            events = store.get_events("alice")
            # An unknown activity type is recorded under ``activity:<type>``.
            assert any(e.get("type") == "activity:custom_step" for e in events)
        finally:
            store.close()

    async def test_on_activity_skipped_when_capture_disabled(self, tmp_path):
        store, out = _make(tmp_path, capture_activity=False)
        try:
            out.on_activity("custom_step", "[stepname] ignored")
            await out.drain()
            store.flush()
            # Capture off → nothing recorded.
            await out.drain()
            assert store.get_events("alice") == []
        finally:
            store.close()

    async def test_on_activity_with_metadata_records_when_enabled(self, tmp_path):
        store, out = _make(tmp_path, capture_activity=True)
        try:
            out.on_activity_with_metadata(
                "custom_step", "[stepname] meta thing", {"weight": 5}
            )
            await out.drain()
            store.flush()
            events = store.get_events("alice")
            assert any(e.get("type") == "activity:custom_step" for e in events)
        finally:
            store.close()

    async def test_on_activity_with_metadata_skipped_when_disabled(self, tmp_path):
        store, out = _make(tmp_path, capture_activity=False)
        try:
            out.on_activity_with_metadata("custom_step", "[x] ignored", {"weight": 5})
            await out.drain()
            store.flush()
            assert store.get_events("alice") == []
        finally:
            store.close()


# -- defensive store-failure branches -----------------------------


class TestStoreFailureBranches:
    async def test_write_stream_record_failure_swallowed(self, tmp_path):
        # If the durable open_text slot write raises while buffering a
        # chunk, write_stream logs + swallows it (output keeps streaming).
        store, out = _make(tmp_path)
        try:
            original_setitem = type(store.state).__setitem__

            def _flaky_setitem(self_state, key, value):
                if key.endswith(":open_text"):
                    raise RuntimeError("slot write exploded")
                return original_setitem(self_state, key, value)

            store.state.__class__.__setitem__ = _flaky_setitem
            try:
                # A chunk past the flush gate forces the slot write, which
                # raises — write_stream must swallow it.
                await out.write_stream("z" * 600)
            finally:
                store.state.__class__.__setitem__ = original_setitem
        finally:
            store.close()

    async def test_processing_end_snapshot_id_failure_swallowed(self, tmp_path):
        # If writing snapshot_event_id raises, on_processing_end logs +
        # continues to the state-save block rather than aborting.
        agent = _FakeAgent()
        store, out = _make(tmp_path, agent=agent)
        try:
            original_setitem = type(store.state).__setitem__

            def _flaky_setitem(self_state, key, value):
                if key.endswith(":snapshot_event_id"):
                    raise RuntimeError("state write exploded")
                return original_setitem(self_state, key, value)

            import kohakuterrarium.session.output.output as out_mod  # noqa: F401

            # Patch the bound state object's class method via the instance.
            store.state.__class__.__setitem__ = _flaky_setitem
            try:
                await out.on_processing_end()
            finally:
                store.state.__class__.__setitem__ = original_setitem
            # State save still ran (scratchpad persisted despite the
            # snapshot-id failure).
            assert store.load_scratchpad("alice") == {"k": "v"}
        finally:
            store.close()

    async def test_processing_end_state_save_failure_swallowed(self, tmp_path):
        agent = _FakeAgent()
        store, out = _make(tmp_path, agent=agent)
        try:

            def _boom(*a, **kw):
                raise RuntimeError("save_state exploded")

            store.save_state = _boom
            # Must not raise even though the state save fails.
            await out.on_processing_end()
        finally:
            store.close()

    async def test_processing_end_flush_failure_swallowed(self, tmp_path):
        agent = _FakeAgent()
        store, out = _make(tmp_path, agent=agent)
        try:

            def _boom():
                raise RuntimeError("flush exploded")

            store.flush = _boom
            # Must not raise even though the end-of-turn flush fails.
            await out.on_processing_end()
        finally:
            store._closed = True


class TestWriteBehindQueue:
    """S4b: event appends ride the store's affinity thread, drain at boundaries."""

    async def test_activity_burst_does_not_block_event_loop(self, tmp_path):
        # Hold the first append until the event loop releases it. This proves
        # the burst and drain yield without timing the hosted runner's load.
        store, out = _make(tmp_path)
        loop = asyncio.get_running_loop()
        entered = asyncio.Event()
        release = threading.Event()
        timed_out = threading.Event()
        first_append = True
        try:
            real_append = store.append_event

            def slow_append(*args, **kwargs):
                nonlocal first_append
                if first_append:
                    first_append = False
                    loop.call_soon_threadsafe(entered.set)
                    if not release.wait(timeout=5):
                        timed_out.set()
                return real_append(*args, **kwargs)

            store.append_event = slow_append
            for i in range(12):
                out.on_activity_with_metadata(
                    "tool_done",
                    f"[bash] r{i}",
                    {"job_id": f"j{i}", "result": "x" * 300},
                )
            await asyncio.wait_for(entered.wait(), timeout=5)
            assert not timed_out.is_set(), "activity append blocked the event loop"
            draining = asyncio.create_task(out.drain())
            await asyncio.sleep(0)
            assert not draining.done(), "drain returned before the queued write"
            release.set()
            await asyncio.wait_for(draining, timeout=5)
            # Every queued event reached the store.
            evts = [e for e in store.get_events("alice") if e["type"] == "tool_result"]
            assert len(evts) == 12
        finally:
            release.set()
            await out.drain()
            store.close()

    async def test_burst_preserves_fifo_order(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            for i in range(50):
                out.on_activity_with_metadata(
                    "tool_done",
                    f"[bash] r{i}",
                    {"job_id": f"j{i}", "result": str(i)},
                )
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "tool_result"]
            assert [e["call_id"] for e in evts] == [f"j{i}" for i in range(50)]
        finally:
            store.close()

    async def test_drain_is_idempotent_and_completes(self, tmp_path):
        store, out = _make(tmp_path)
        try:
            for i in range(5):
                out.on_activity("tool_start", f"[bash] {i}")
            await out.drain()
            store.flush()
            first = [e for e in store.get_events("alice") if e["type"] == "tool_call"]
            await out.drain()  # a second drain is a no-op, not a duplicate
            again = [e for e in store.get_events("alice") if e["type"] == "tool_call"]
            assert len(first) == 5
            assert len(again) == 5
        finally:
            store.close()

    async def test_inline_fallback_for_stores_without_submit(self, tmp_path):
        # Duck-typed stores without an affinity executor keep the old
        # inline-append behavior.
        store, out = _make(tmp_path)
        try:
            calls = []
            store.submit = None  # attribute exists but is not callable

            def fake_append(*args, **kwargs):
                calls.append(args[1])

            store.append_event = fake_append
            out.on_activity("tool_start", "[bash] x")
            assert calls == ["tool_call"]
        finally:
            store.close()

    async def test_drain_cancellation_does_not_drop_queued_events(self, tmp_path):
        # Reviewer-reproduced defect: a turn cancelled mid-drain must not
        # silently drop events that were already emitted. The in-flight
        # write is shielded and not-yet-started writes return to the queue.
        import pytest

        store, out = _make(tmp_path)
        try:
            real_append = store.append_event

            def slow_append(*args, **kwargs):
                time.sleep(0.1)
                return real_append(*args, **kwargs)

            store.append_event = slow_append
            for i in range(3):
                out.on_activity("tool_start", f"[bash] {i}")

            task = asyncio.create_task(out.drain())
            await asyncio.sleep(0.05)  # drain is now awaiting the first write
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

            # The next drain (turn boundary / stop) persists everything.
            await out.drain()
            store.flush()
            evts = [e for e in store.get_events("alice") if e["type"] == "tool_call"]
            assert len(evts) == 3
        finally:
            store.close()


class _MutableScratchpad:
    def __init__(self, data=None):
        self.data = dict(data or {})

    def to_dict(self):
        return dict(self.data)


class TestImmediateScratchpadSave:
    async def test_save_scratchpad_persists_without_turn_end(self, tmp_path):
        agent = _FakeAgent()
        agent.session.scratchpad = _MutableScratchpad({"project": "now"})
        store, out = _make(tmp_path, agent)
        try:
            out.save_scratchpad()
            await out.drain()
            assert store.load_scratchpad("alice") == {"project": "now"}
        finally:
            store.close(update_status=False)

    async def test_rapid_saves_coalesce_to_one_write_and_latest_snapshot(
        self, tmp_path
    ):
        agent = _FakeAgent()
        pad = _MutableScratchpad({"n": "0"})
        agent.session.scratchpad = pad
        store, out = _make(tmp_path, agent)
        entered, release = threading.Event(), threading.Event()
        writes = []
        original = store.save_state

        def slow_save(name, **kwargs):
            writes.append(kwargs["scratchpad"]["n"])
            if len(writes) == 1:
                entered.set()
                assert release.wait(10)
            original(name, **kwargs)

        store.save_state = slow_save
        try:
            out.save_scratchpad()
            assert await asyncio.to_thread(entered.wait, 10)
            for i in range(1, 6):
                pad.data["n"] = str(i)
                out.save_scratchpad()
            assert len(out._pending_writes) == 1
            release.set()
            await out.drain()
            assert writes == ["0", "5"]
            assert store.load_scratchpad("alice") == {"n": "5"}

            pad.data["n"] = "after"
            out.save_scratchpad()
            await out.drain()
            assert store.load_scratchpad("alice") == {"n": "after"}
        finally:
            release.set()
            store.close(update_status=False)

    async def test_toggle_during_turn_snapshot_is_not_overwritten(self, tmp_path):
        agent = _FakeAgent()
        pad = _MutableScratchpad({"skills.enabled": '{"alpha": true}'})
        agent.session.scratchpad = pad
        store, out = _make(tmp_path, agent)
        entered, release = threading.Event(), threading.Event()
        original_persist = out._persist_turn_snapshot

        def slow_persist(*args):
            entered.set()
            assert release.wait(10)
            original_persist(*args)

        out._persist_turn_snapshot = slow_persist
        try:
            ending = asyncio.create_task(out.on_processing_end())
            assert await asyncio.to_thread(entered.wait, 10)
            pad.data["skills.enabled"] = '{"alpha": false}'
            out.save_scratchpad()
            release.set()
            await ending
            await out.drain()
            saved = store.load_scratchpad("alice")["skills.enabled"]
            assert saved == '{"alpha": false}'
        finally:
            release.set()
            await out.drain()
            store.close(update_status=False)


class TestOpenTextAffinity:
    async def test_stream_slot_writes_use_store_worker_and_clear_after_durable_event(
        self, tmp_path, monkeypatch
    ):
        store, out = _make(tmp_path)
        writes = []
        durable_on_clear = []
        vault_type = type(store.state)
        original_set = vault_type.__setitem__

        def observe(vault, key, value):
            if vault is store.state and key == "alice:open_text":
                writes.append(threading.get_ident())
                if value == "":
                    with SessionReadView(store.path) as reader:
                        durable_on_clear.extend(
                            event["content"]
                            for _, event in reader.items("events", prefix="alice:e")
                            if event.get("type") == "text_chunk"
                        )
            return original_set(vault, key, value)

        monkeypatch.setattr(vault_type, "__setitem__", observe)
        try:
            worker = await store.run(threading.get_ident)
            await out.write_stream("x" * 512)
            await out.drain()
            assert store.state.get("alice:open_text") == "x" * 512
            out._record("boundary", {})
            await out.drain()
            assert writes and set(writes) == {worker}
            assert durable_on_clear == ["x" * 512]
            assert store.state.get("alice:open_text") == ""
        finally:
            await out.drain()
            store.close()

    async def test_failed_text_event_keeps_durable_recovery_slot(
        self, tmp_path, monkeypatch
    ):
        store, out = _make(tmp_path)
        original_append = store.append_event

        def fail_text(prefix, event_type, data, **kwargs):
            if event_type == "text_chunk":
                raise OSError("injected event write failure")
            return original_append(prefix, event_type, data, **kwargs)

        try:
            await out.write_stream("recover me" * 64)
            await out.drain()
            monkeypatch.setattr(store, "append_event", fail_text)
            out._record("boundary", {})
            await out.drain()
            with SessionReadView(store.path) as reader:
                assert reader.get("state", "alice:open_text") == "recover me" * 64
            assert not [
                e for e in store.get_events("alice") if e["type"] == "text_chunk"
            ]
        finally:
            await out.drain()
            store.close()


@pytest.mark.parametrize("boundary", ["flush", "stop"])
@pytest.mark.parametrize("prefix", ["", "x" * 600], ids=["short", "after-checkpoint"])
async def test_graceful_boundary_persists_uncheckpointed_tail(
    tmp_path, monkeypatch, boundary, prefix
):
    # Keep the final short chunk below the time gate as well as the size gate.
    monkeypatch.setattr(
        "kohakuterrarium.session.output.text_buffer._FLUSH_SECONDS", 3600
    )
    store, output = _make(tmp_path, _FakeAgent(turn=3, branch=2))
    try:
        if prefix:
            await output.write_stream(prefix)
            await output.drain()
            assert store.state.get("alice:open_text") == prefix
        await output.write_stream("TAIL")
        await getattr(output, boundary)()
        # Repeated lifecycle calls must not duplicate the finalized segment.
        await output.flush()
        await output.stop()
        chunks = [e for e in store.get_events("alice") if e["type"] == "text_chunk"]
        assert len(chunks) == 1
        assert chunks[0]["content"] == prefix + "TAIL"
        assert chunks[0]["turn_index"] == 3
        assert chunks[0]["branch_id"] == 2
        assert not store.state.get("alice:open_text")
    finally:
        store.close(update_status=False)
    reopened = SessionStore(str(tmp_path / "x.kohakutr"))
    try:
        recovered = SessionOutput("alice", reopened, None)
        await recovered.drain()
        chunks = [e for e in reopened.get_events("alice") if e["type"] == "text_chunk"]
        assert [e["content"] for e in chunks] == [prefix + "TAIL"]
    finally:
        reopened.close(update_status=False)
