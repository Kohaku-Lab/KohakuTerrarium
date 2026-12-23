"""Unit tests for :mod:`kohakuterrarium.studio.node.attach.event_stream`."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.compact.manager import CompactConfig
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.serial_lock import LockedCall
from kohakuterrarium.llm.cost import no_cost
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach import event_stream as es_mod
from kohakuterrarium.studio.node.attach.event_stream import (
    StreamOutput,
    _parse_detail,
    get_event_log,
    session_info_frame,
)
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.testing.terrarium import _FakeAgent

# ── _parse_detail / get_event_log ────────────────────────────


class TestParseDetail:
    def test_no_prefix(self):
        assert _parse_detail("plain text") == ("unknown", "plain text")

    def test_prefix_with_text(self):
        assert _parse_detail("[bash] running ls") == ("bash", "running ls")

    def test_only_bracket(self):
        # Bracketed-then-closed → returns the bracketed name with empty body.
        assert _parse_detail("[bash]") == ("bash", "")


class TestGetEventLog:
    def test_creates_log_on_demand(self):
        es_mod._event_logs.clear()
        log = get_event_log("key-1")
        assert list(log) == []
        # Subsequent call returns same ring.
        assert get_event_log("key-1") is log

    def test_independent_logs_per_key(self):
        es_mod._event_logs.clear()
        a = get_event_log("a")
        b = get_event_log("b")
        a.append("x")
        assert list(b) == []


# ── session_info_frame ─────────────────────────────────────


class TestSessionInfoFrame:
    def _creature(self, store=None):
        agent = _FakeAgent(name="alice")
        agent.session_store = store
        agent.compact_manager = SimpleNamespace(
            config=CompactConfig(max_tokens=8000, threshold=0.75)
        )
        return SimpleNamespace(name="alice", agent=agent, config_name="cfg")

    def test_carries_backend_totals_and_context(self):
        store = SimpleNamespace(
            state={
                "alice:token_usage": {
                    "total_input_tokens": 1200,
                    "total_output_tokens": 300,
                    "total_cached_tokens": 100,
                    "last_prompt_tokens": 650,
                }
            }
        )
        frame = session_info_frame(self._creature(store))
        assert frame["source"] == "alice"
        assert frame["token_usage"] == {
            "prompt": 1200,
            "completion": 300,
            "cached": 100,
            "total": 1500,
            **no_cost(),
            "unpriced_tokens": 1500,
        }
        assert frame["context_tokens"] == 650
        assert frame["max_context"] == 8000
        assert frame["context_window"] is None
        assert frame["compact_threshold"] == 6000

    def test_carries_the_preset_context_window(self):
        creature = self._creature()
        creature.agent.llm._profile_context_window = 1_000_000
        assert session_info_frame(creature)["context_window"] == 1_000_000

    def test_carries_what_waits_and_streams_its_changes(self):
        waiting = [{"id": "e1", "kind": "message", "from": "bob", "preview": "hi"}]
        creature = self._creature()
        assert session_info_frame(creature)["waiting"] == []
        creature.agent.waiting_events = waiting
        assert session_info_frame(creature)["waiting"] == waiting
        q: asyncio.Queue = asyncio.Queue()
        StreamOutput("alice", q, []).on_activity_with_metadata(
            "event_queue", "", {"waiting": waiting}
        )
        frame = q.get_nowait()
        assert (frame["activity_type"], frame["waiting"]) == ("event_queue", waiting)

    def test_session_info_activity_forwards_context_window(self):
        q: asyncio.Queue = asyncio.Queue()
        so = StreamOutput("alice", q, [])
        so.on_activity_with_metadata(
            "session_info",
            "Model switched",
            {"max_context": 500_000, "context_window": 1_000_000},
        )
        frame = q.get_nowait()
        assert (frame["max_context"], frame["context_window"]) == (500_000, 1_000_000)

    def test_fresh_creature_reports_zero(self):
        frame = session_info_frame(self._creature())
        assert frame["token_usage"]["total"] == 0
        assert frame["context_tokens"] == 0

    def test_carries_history_edit_capability_for_a_plain_agent(self):
        frame = session_info_frame(self._creature())
        assert frame["capabilities"] == {"history_edit": True}

    def test_carries_no_history_edit_for_external_without_interface(self):
        creature = self._creature()
        type(creature.agent).is_external_creature = True
        try:
            creature.agent.supports = lambda interface: interface != "history_edit"
            frame = session_info_frame(creature)
            assert frame["capabilities"] == {"history_edit": False}
        finally:
            del type(creature.agent).is_external_creature


class TestTokenFramePassthrough:
    def test_running_totals_reach_the_client(self):
        q: asyncio.Queue = asyncio.Queue()
        so = StreamOutput("alice", q, [])
        so.on_activity_with_metadata(
            "token_usage",
            "[llm] tokens",
            {
                "prompt_tokens": 10,
                "totals": {"prompt": 510, "completion": 20, "cached": 0, "total": 530},
                "context_tokens": 10,
            },
        )
        frame = q.get_nowait()
        assert frame["totals"]["total"] == 530
        assert frame["context_tokens"] == 10

    def test_compaction_context_reset_reaches_the_client(self):
        q: asyncio.Queue = asyncio.Queue()
        so = StreamOutput("alice", q, [])
        so.on_activity_with_metadata(
            "compact_complete", "[compact] done", {"round": 1, "context_tokens": 0}
        )
        assert q.get_nowait()["context_tokens"] == 0


# ── StreamOutput sync hooks ────────────────────────────────


@pytest.fixture
def _stream():
    q = asyncio.Queue()
    log: list = []
    so = StreamOutput("src", q, log)
    return so, q, log


class TestStreamOutputSync:
    async def test_lifecycle_methods_are_noops(self, _stream):
        so, q, log = _stream
        # start/stop/flush are pure lifecycle no-ops — they must not
        # emit any frame onto the queue or the event log.
        await so.start()
        await so.stop()
        await so.flush()
        assert q.empty()
        assert log == []

    async def test_write_basic(self, _stream):
        so, q, log = _stream
        await so.write("hello")
        msg = q.get_nowait()
        assert msg["type"] == "text"
        assert msg["content"] == "hello"
        assert msg["source"] == "src"
        assert log[0]["type"] == "text"

    async def test_write_stream_empty_ignored(self, _stream):
        so, q, _log = _stream
        await so.write_stream("")
        assert q.empty()

    async def test_write_stream_chunk(self, _stream):
        so, q, _log = _stream
        await so.write_stream("chunk")
        assert q.get_nowait()["content"] == "chunk"

    async def test_processing_markers(self, _stream):
        so, q, _log = _stream
        await so.on_processing_start()
        await so.on_processing_end()
        assert q.get_nowait()["type"] == "processing_start"
        assert q.get_nowait()["type"] == "processing_end"

    def test_on_activity(self, _stream):
        so, q, _log = _stream
        so.on_activity("tool_call", "[bash] ls -la")
        msg = q.get_nowait()
        assert msg["activity_type"] == "tool_call"
        assert msg["name"] == "bash"
        assert msg["detail"] == "ls -la"

    def test_on_activity_with_metadata(self, _stream):
        so, q, _log = _stream
        so.on_activity_with_metadata(
            "tool_call",
            "[bash] ls",
            metadata={
                "args": ["-la"],
                "job_id": "j1",
                "pending_id": "c_input",
                "unknown_key": "x",
            },
        )
        msg = q.get_nowait()
        assert msg["args"] == ["-la"]
        assert msg["job_id"] == "j1"
        assert msg["pending_id"] == "c_input"
        # Unknown keys are filtered.
        assert "unknown_key" not in msg

    def test_a_wait_for_the_lock_reaches_the_page_with_the_job_that_holds_it(
        self, _stream
    ):
        so, q, _log = _stream
        agent = SimpleNamespace(
            output_router=SimpleNamespace(notify_activity=so.on_activity_with_metadata)
        )
        executor = Executor()
        executor._agent = agent
        call = LockedCall("edit_1", "edit", "a.py")
        executor._emit_waiting_for(call, LockedCall("bash_9", "bash", "npm run dev"))
        msg = q.get_nowait()
        assert (msg["activity_type"], msg["job_id"]) == ("tool_waiting", "edit_1")
        assert (
            msg["waiting_for"],
            msg["waiting_for_tool"],
            msg["waiting_for_about"],
        ) == ("bash_9", "bash", "npm run dev")
        while not q.empty():
            q.get_nowait()
        executor._emit_waiting_for(call, None)
        assert q.get_nowait()["waiting_for"] == ""

    def test_subagent_model_identity_is_streamed(self, _stream):
        so, q, _log = _stream
        so.on_activity_with_metadata(
            "subagent_start",
            "[explore] task",
            metadata={
                "job_id": "j1",
                "subagent": "explore",
                "llm_name": "openai/worker@reasoning=high",
                "model": "gpt-worker",
            },
        )
        msg = q.get_nowait()
        assert msg["name"] == "explore"
        assert msg["llm_name"] == "openai/worker@reasoning=high"
        assert msg["model"] == "gpt-worker"

    def test_assistant_reasoning_metadata_streams_segments(self, _stream):
        so, q, _log = _stream
        so.on_activity_with_metadata(
            "assistant_reasoning",
            "turn 2 assistant reasoning",
            metadata={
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
        msg = q.get_nowait()
        assert msg["activity_type"] == "assistant_reasoning"
        assert msg["reasoning_content"] == "think"
        assert msg["_kt_assistant_segments"][0]["text"] == "think"

    def test_tool_done_streams_preview_not_full_output(self, _stream):
        so, q, _log = _stream
        full = "x" * 200_000
        so.on_activity_with_metadata(
            "tool_done",
            "[bash] big",
            metadata={
                "job_id": "j1",
                "output": full,
                "output_preview": full[:5000],
            },
        )
        msg = q.get_nowait()
        assert msg["type"] == "activity"
        assert msg["output"] == full[:5000]
        assert len(msg["output"]) == 5000
        mirror = q.get_nowait()
        assert mirror["type"] == "tool_done"
        assert mirror["output"] == full[:5000]
        # The raw full output never leaves the process over the stream.
        assert full not in (msg["output"], mirror["output"])

    def test_tool_done_streams_bounded_artifact_metadata(self, _stream):
        so, q, _log = _stream
        artifacts = [
            {
                "kind": "image",
                "relative_path": "generated_images/x.png",
                "url": "/api/sessions/s1/artifacts/generated_images/x.png",
            }
        ]
        so.on_activity_with_metadata(
            "tool_done",
            "[grok_image_gen] done",
            metadata={"job_id": "j1", "tool_metadata": {"artifacts": artifacts}},
        )

        msg = q.get_nowait()
        assert msg["tool_metadata"] == {"artifacts": artifacts}

    def test_tool_done_streams_structured_media_result(self, _stream):
        so, q, _log = _stream
        result = [
            {
                "type": "image_url",
                "image_url": {
                    "url": "/api/sessions/s1/artifacts/generated_images/x.png"
                },
            }
        ]
        so.on_activity_with_metadata(
            "tool_done",
            "[grok_image_gen] done",
            metadata={"job_id": "j1", "result": result},
        )

        msg = q.get_nowait()
        assert msg["result"] == result

    def test_on_assistant_image(self, _stream):
        so, q, _log = _stream
        so.on_assistant_image(
            "http://x.com/img.png",
            detail="high",
            source_type="tool",
            source_name="dalle",
            revised_prompt="new prompt",
        )
        msg = q.get_nowait()
        assert msg["type"] == "image"
        assert msg["url"] == "http://x.com/img.png"
        assert msg["meta"]["source_type"] == "tool"

    def test_on_assistant_image_no_meta(self, _stream):
        so, q, _log = _stream
        so.on_assistant_image("http://x.com/img.png")
        msg = q.get_nowait()
        assert "meta" not in msg

    def test_on_supersede(self, _stream):
        so, q, _log = _stream
        so.on_supersede("evt-1")
        msg = q.get_nowait()
        assert msg["type"] == "ui_supersede"
        assert msg["event_id"] == "evt-1"


# ── StreamOutput.emit (native event consumer) ────────────────


def _evt(type_, **kw):
    return OutputEvent(type=type_, **kw)


class TestStreamOutputEmit:
    @pytest.mark.parametrize("kind", ["assistant_round_start", "assistant_message"])
    async def test_canonical_history_events_do_not_duplicate_display(self, kind):
        queue = asyncio.Queue()
        log = []
        out = StreamOutput("src", queue, log)
        await out.emit(
            OutputEvent(
                type=kind,
                payload={"message": {"role": "assistant", "content": "saved"}},
            )
        )
        assert queue.empty()
        assert log == []

    async def test_text_event(self, _stream):
        so, q, _log = _stream
        await so.emit(_evt("text", content="hi"))
        msg = q.get_nowait()
        assert msg["type"] == "text"
        assert msg["content"] == "hi"
        assert msg["source"] == "src"

    async def test_text_event_empty_skipped(self, _stream):
        so, q, _log = _stream
        await so.emit(_evt("text", content=""))
        assert q.empty()

    async def test_processing_events(self, _stream):
        so, q, _log = _stream
        await so.emit(_evt("processing_start", payload={"request_id": "regen-1"}))
        await so.emit(_evt("processing_end"))
        started = q.get_nowait()
        assert started["type"] == "processing_start"
        assert started["source"] == "src"
        assert started["request_id"] == "regen-1"
        assert q.get_nowait()["type"] == "processing_end"

    async def test_user_input_without_an_identity_is_skipped(self, _stream):
        so, q, _log = _stream
        await so.emit(_evt("user_input", content="hi"))
        assert q.empty()

    async def test_user_input_reaches_other_clients_but_not_its_sender(self):
        own: set[str] = {"p1"}
        sender_q, watcher_q = asyncio.Queue(), asyncio.Queue()
        sender = StreamOutput("src", sender_q, [], own_inputs=own)
        watcher = StreamOutput("src", watcher_q, [])
        event = _evt(
            "user_input",
            content="hi",
            payload={"pending_id": "p1", "turn_index": 3, "branch_id": 1},
        )
        await sender.emit(event)
        await watcher.emit(event)
        assert sender_q.empty() and own == set()
        frame = watcher_q.get_nowait()
        assert (frame["type"], frame["content"], frame["pending_id"]) == (
            "user_input",
            "hi",
            "p1",
        )
        assert (frame["turn_index"], frame["branch_id"]) == (3, 1)
        # Only the sender's first copy is dropped: a rerun of that turn shows.
        await sender.emit(event)
        assert sender_q.get_nowait()["pending_id"] == "p1"

    async def test_assistant_image_event(self, _stream):
        so, q, _log = _stream
        await so.emit(
            _evt(
                "assistant_image",
                payload={
                    "url": "http://x.com",
                    "detail": "auto",
                    "source_type": "model",
                },
            )
        )
        msg = q.get_nowait()
        assert msg["type"] == "image"
        assert msg["url"] == "http://x.com"
        assert msg["detail"] == "auto"
        assert msg["meta"]["source_type"] == "model"

    async def test_resume_batch_skipped(self, _stream):
        so, q, _log = _stream
        await so.emit(_evt("resume_batch"))
        assert q.empty()

    @pytest.mark.parametrize(
        "kind",
        ["ask_text", "confirm", "selection", "progress", "notification", "card"],
    )
    async def test_legacy_kinds_go_out_as_widget_frames(self, kind, _stream):
        so, q, _log = _stream
        router = OutputRouter(so)
        await router.emit(
            _evt(
                kind,
                id="evt-1",
                interactive=True,
                surface="modal",
                payload={"prompt": "?"},
                timeout_s=10,
            )
        )
        msg = q.get_nowait()
        assert msg["type"] == "widget" and msg["event_id"] == "evt-1"
        assert msg["timeout_s"] == 10 and msg["surface"] == "modal"
        assert msg["interactive"] is True
        assert msg["payload"] == {
            "renderer": f"kt.{kind}",
            "version": 1,
            "title": "",
            "spec": {"prompt": "?"},
            "state": {},
            "fallback": "?",
            "routing": "drop",
        }

    async def test_progress_update_sends_the_merged_spec(self, _stream):
        so, q, _log = _stream
        router = OutputRouter(so)
        await router.emit(_evt("progress", id="p1", payload={"label": "a", "value": 1}))
        await router.emit(_evt("progress", update_target="p1", payload={"value": 2}))
        q.get_nowait()
        msg = q.get_nowait()
        assert msg["type"] == "widget" and msg["event_id"] == "p1"
        assert msg["update_target"] == "p1"
        assert msg["payload"]["spec"] == {"label": "a", "value": 2}

    async def test_ui_supersede_becomes_widget_close(self, _stream):
        so, q, _log = _stream
        router = OutputRouter(so)
        await router.emit(_evt("ui_supersede", payload={"event_id": "e1"}))
        msg = q.get_nowait()
        assert msg["type"] == "widget_close" and msg["event_id"] == "e1"
        assert msg["payload"] == {"reason": "superseded"}

    async def test_unknown_kind_no_metadata(self, _stream):
        so, q, _log = _stream
        await so.emit(_evt("custom_kind", content="[name] info"))
        msg = q.get_nowait()
        assert msg["type"] == "activity"
        assert msg["activity_type"] == "custom_kind"

    async def test_unknown_kind_with_metadata(self, _stream):
        so, q, _log = _stream
        await so.emit(
            _evt("custom_kind", content="[name] info", payload={"args": ["x"]})
        )
        msg = q.get_nowait()
        assert msg["args"] == ["x"]


# ── Branch tagging via the optional ``agent`` arg ────────────


class _StubAgent:
    """Minimal agent stub for the branch-tag tests.

    The real ``Agent`` has many fields; only ``_turn_index`` /
    ``_branch_id`` matter for the tagging path. Anything else the
    StreamOutput might reach for is left absent on purpose so we
    catch unintended coupling.
    """

    def __init__(self, turn: int | None = None, branch: int | None = None):
        self._turn_index = turn
        self._branch_id = branch


class TestStreamOutputBranchTagging:
    """Frontend depends on every streaming frame carrying
    ``turn_index`` + ``branch_id`` so it can route chunks to the
    branch the user is currently viewing. Without these the chat
    panel can't tell a regen / edit-rerun stream apart from the
    sibling branch the user clicked back to. The tagging path lives
    inside ``_put``, so every frame the StreamOutput emits is
    affected — text chunks, processing markers, activities, image
    events, supersede notices.
    """

    async def test_text_chunk_tagged(self):
        q = asyncio.Queue()
        log: list = []
        agent = _StubAgent(turn=3, branch=2)
        so = StreamOutput("src", q, log, agent=agent)
        await so.write_stream("chunk")
        msg = q.get_nowait()
        assert msg["turn_index"] == 3
        assert msg["branch_id"] == 2

    async def test_processing_markers_tagged(self):
        q = asyncio.Queue()
        agent = _StubAgent(turn=5, branch=7)
        so = StreamOutput("src", q, [], agent=agent)
        await so.on_processing_start()
        await so.on_processing_end()
        start = q.get_nowait()
        end = q.get_nowait()
        assert start["turn_index"] == 5 and start["branch_id"] == 7
        assert end["turn_index"] == 5 and end["branch_id"] == 7

    def test_activity_tagged(self):
        q = asyncio.Queue()
        agent = _StubAgent(turn=1, branch=4)
        so = StreamOutput("src", q, [], agent=agent)
        so.on_activity("tool_call", "[bash] ls")
        # activity_with_metadata also goes via _put — the typed mirror
        # gets the same tag for free.
        msg = q.get_nowait()
        assert msg["turn_index"] == 1
        assert msg["branch_id"] == 4

    async def test_no_agent_means_no_branch_tag(self):
        # Legacy call sites (and tests) construct StreamOutput without
        # an agent. Frames stay un-tagged so the frontend treats them
        # as branch-agnostic and falls back to its legacy behaviour.
        q = asyncio.Queue()
        so = StreamOutput("src", q, [])
        await so.write_stream("chunk")
        msg = q.get_nowait()
        assert "turn_index" not in msg
        assert "branch_id" not in msg

    async def test_unassigned_branch_skipped(self):
        # Very early in agent startup ``_turn_index`` / ``_branch_id``
        # are 0 — not yet assigned. Tagging them would write
        # ``branch_id=0`` everywhere, which the frontend's branch gate
        # would treat as a real (mismatching) branch. The guard in
        # ``_current_turn_branch`` returns (None, None) until both
        # fields are >= 1.
        q = asyncio.Queue()
        agent = _StubAgent(turn=0, branch=0)
        so = StreamOutput("src", q, [], agent=agent)
        await so.write_stream("chunk")
        msg = q.get_nowait()
        assert "turn_index" not in msg
        assert "branch_id" not in msg

    def test_explicit_metadata_not_overwritten(self):
        # ``on_activity_with_metadata`` already populates ``turn_index``
        # from the metadata dict before ``_put`` runs. The tagging
        # path must preserve that explicit value (the metadata might
        # carry a different turn for a deferred event) rather than
        # clobber it with the agent's current turn.
        q = asyncio.Queue()
        agent = _StubAgent(turn=10, branch=2)
        so = StreamOutput("src", q, [], agent=agent)
        so.on_activity_with_metadata(
            "tool_done",
            "[bash] done",
            metadata={"turn_index": 5, "branch_id": 9, "job_id": "j1"},
        )
        msg = q.get_nowait()
        assert msg["turn_index"] == 5
        assert msg["branch_id"] == 9
        assert msg["job_id"] == "j1"


def test_event_log_ring_buffer_bounds_replay_history():
    """The in-memory replay log must not grow past _EVENT_LOG_MAX frames."""
    import kohakuterrarium.studio.node.attach.event_stream as mod

    key = "ringtest:creature"
    log = mod.get_event_log(key)
    log.clear()
    try:
        q = asyncio.Queue()
        out = StreamOutput("creature", q, log)
        for i in range(mod._EVENT_LOG_MAX + 50):
            out._put({"type": "text", "content": f"c{i}"})
        assert len(log) == mod._EVENT_LOG_MAX
        # Newest frames retained, oldest evicted.
        assert log[-1]["content"] == f"c{mod._EVENT_LOG_MAX + 49}"
        assert log[0]["content"] == "c50"
    finally:
        mod._event_logs.pop(key, None)


class TestStreamOutputAwaitingBackground:
    """A turn that ends only to wait for deliverable background jobs is not
    a completion for attention purposes. The processing_end frame must carry
    ``awaiting_background`` so the client suppresses its completed edge."""

    async def test_processing_end_flags_awaiting_background(self):
        q = asyncio.Queue()
        agent = _StubAgent(turn=1, branch=1)
        agent._turn_dispatched_bg = {"job_1"}
        so = StreamOutput("src", q, [], agent=agent)
        await so.on_processing_end()
        msg = q.get_nowait()
        assert msg["type"] == "processing_end"
        assert msg["awaiting_background"] is True

    async def test_processing_end_without_bg_jobs_has_no_flag(self):
        q = asyncio.Queue()
        agent = _StubAgent(turn=1, branch=1)
        agent._turn_dispatched_bg = set()
        so = StreamOutput("src", q, [], agent=agent)
        await so.on_processing_end()
        msg = q.get_nowait()
        assert "awaiting_background" not in msg

    async def test_processing_end_without_agent_has_no_flag(self):
        # Legacy construction without an agent must stay flag-free.
        q = asyncio.Queue()
        so = StreamOutput("src", q, [])
        await so.on_processing_end()
        assert "awaiting_background" not in q.get_nowait()

    async def test_processing_end_via_emit_carries_the_flag(self):
        # The typed-emit arm must produce the same annotated frame as the
        # hook path — a direct emit must not bypass awaiting_background.
        q = asyncio.Queue()
        agent = _StubAgent(turn=1, branch=1)
        agent._turn_dispatched_bg = {"job_1"}
        so = StreamOutput("src", q, [], agent=agent)
        await so.emit(_evt("processing_end"))
        msg = q.get_nowait()
        assert msg["type"] == "processing_end"
        assert msg["awaiting_background"] is True

    async def test_processing_start_never_flagged(self):
        q = asyncio.Queue()
        agent = _StubAgent(turn=1, branch=1)
        agent._turn_dispatched_bg = {"job_1"}
        so = StreamOutput("src", q, [], agent=agent)
        await so.on_processing_start()
        msg = q.get_nowait()
        assert msg["type"] == "processing_start"
        assert "awaiting_background" not in msg


class TestStreamOutputWidgets:
    def test_hello_replaces_renderers_and_refreshes_the_router(self):
        so = StreamOutput("src", asyncio.Queue(), [])
        assert so.ui_renderers() == {}, "nothing before a hello"
        router = OutputRouter(OutputRecorder())
        changes = []
        router.add_renderers_listener(lambda old, new: changes.append(new))
        router.add_secondary(so)
        so.set_client_renderers({"kt.ui": 1, "kt.app": 1})
        assert router.ui_renderers() == {"kt.ui": 1, "kt.app": 1}
        so.set_client_renderers({"kt.app": 2, "": 1, "x": 0, "y": True, 3: 1})
        assert so.ui_renderers() == {"kt.app": 2}, "replace, not merge"
        so.set_client_renderers("garbage")
        assert so.ui_renderers() == {}
        assert changes == [{"kt.ui": 1, "kt.app": 1}, {"kt.app": 2}, {}]

    async def test_widget_frames(self, _stream):
        so, q, log = _stream
        await so.on_widget(
            OutputEvent(
                type="widget",
                id="w1",
                surface="canvas",
                interactive=True,
                payload={"renderer": "kt.app", "spec": {}},
            )
        )
        await so.on_widget(
            OutputEvent(
                type="widget", id="w1", update_target="w1", payload={"title": "T"}
            )
        )
        await so.on_widget(
            OutputEvent(
                type="widget_state",
                id="w1",
                update_target="w1",
                payload={"state": {"a": 1}},
            )
        )
        await so.on_widget(
            OutputEvent(type="widget_message", id="w1", update_target="w1")
        )
        await so.on_widget(
            OutputEvent(type="widget_close", id="w1", update_target="w1")
        )
        frames = [q.get_nowait() for _ in range(q.qsize())]
        assert [f["type"] for f in frames] == [
            "widget",
            "widget",
            "widget_state",
            "widget_close",
        ], "widget_message has no client frame"
        assert frames[0]["surface"] == "canvas" and frames[0]["interactive"] is True
        assert "update_target" not in frames[0]
        assert frames[1]["update_target"] == "w1"
        assert frames[2]["state"] == {"a": 1}
        assert all(f["source"] == "src" and f["event_id"] == "w1" for f in frames)
        assert len(log) == 4


class TestLogPosition:
    async def test_frames_carry_the_position_the_session_log_reached(self):
        queue: asyncio.Queue = asyncio.Queue()
        session_output = SimpleNamespace(position=41)
        agent = SimpleNamespace(_session_output=session_output)
        stream = StreamOutput("alice", queue, [], agent=agent)
        await stream.write_stream("a")
        session_output.position = 42
        stream.on_activity_with_metadata("tool_start", "[bash] x", {"job_id": "j"})
        await stream.emit(OutputEvent(type="model_recovery", payload={}))
        frames = [queue.get_nowait() for _ in range(queue.qsize())]
        # A tool start is sent both as an activity and as its own frame type.
        assert [f["log_position"] for f in frames[:-1]] == [41, 42, 42]
        # A frame no log holds has no place in it.
        assert frames[-1]["type"] == "model_recovery"
        assert "log_position" not in frames[-1]

    async def test_frames_of_an_agent_without_a_session_have_none(self):
        queue: asyncio.Queue = asyncio.Queue()
        stream = StreamOutput("alice", queue, [], agent=SimpleNamespace())
        await stream.write_stream("a")
        assert "log_position" not in queue.get_nowait()


class TestOpenTextOnAttach:
    """A viewer attaching mid-segment is sent the text streamed before it."""

    async def test_real_session_output_supplies_the_segment_so_far(self, tmp_path):
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            agent = SimpleNamespace(_turn_index=3, _branch_id=2)
            output = SessionOutput("alice", store, agent)
            agent._session_output = output
            await output.write_stream("Hello, ")
            await output.write_stream("wor")

            queue: asyncio.Queue = asyncio.Queue()
            log: list = []
            stream = StreamOutput("alice", queue, log, agent=agent)
            stream.put_open_text()
            await stream.write_stream("ld")

            frames = [queue.get_nowait() for _ in range(queue.qsize())]
            assert [f["content"] for f in frames] == ["Hello, wor", "ld"]
            assert [f.get("restated", False) for f in frames] == [True, False]
            assert (frames[0]["turn_index"], frames[0]["branch_id"]) == (3, 2)
            assert frames[0]["source"] == "alice"
            assert frames[0]["log_position"] == output.position
            # Only the live chunk enters the replay ring.
            assert [f["content"] for f in log] == ["ld"]

            # Once the segment ends it is an event, and nothing is left to send.
            await output.flush()
            late: asyncio.Queue = asyncio.Queue()
            StreamOutput("alice", late, [], agent=agent).put_open_text()
            assert late.empty()
            assert [e["content"] for e in store.get_events("alice")] == ["Hello, wor"]
        finally:
            store.close()

    def test_an_agent_without_session_output_sends_nothing(self):
        queue: asyncio.Queue = asyncio.Queue()
        StreamOutput("solo", queue, [], agent=SimpleNamespace()).put_open_text()
        StreamOutput("none", queue, [], agent=None).put_open_text()
        assert queue.empty()
