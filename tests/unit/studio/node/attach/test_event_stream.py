"""The frames a client gets of a creature: what it says, does and shows."""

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
    session_info_frame,
)
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.testing.terrarium import _FakeAgent


def _stream(agent=None):
    """A stream of the creature ``src`` and what it sent so far, as a function."""
    queue: asyncio.Queue = asyncio.Queue()
    stream = StreamOutput("src", queue, [], agent=agent)
    return stream, lambda: [queue.get_nowait() for _ in range(queue.qsize())]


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

    def test_fresh_creature_reports_zero(self):
        frame = session_info_frame(self._creature())
        assert frame["token_usage"]["total"] == 0
        assert frame["context_tokens"] == 0

    def test_carries_no_history_edit_for_external_without_interface(self):
        creature = self._creature()
        type(creature.agent).is_external_creature = True
        try:
            creature.agent.supports = lambda interface: interface != "history_edit"
            frame = session_info_frame(creature)
            assert frame["capabilities"] == {"history_edit": False}
        finally:
            del type(creature.agent).is_external_creature


ARTIFACTS = [{"kind": "image", "relative_path": "generated_images/x.png"}]
PICTURE = [{"type": "image_url", "image_url": {"url": "/api/x.png"}}]
WAITING = [{"id": "e1", "kind": "message", "from": "bob", "preview": "hi"}]


@pytest.mark.parametrize(
    "kind, detail, metadata, sent",
    [
        (
            "tool_call",
            "[bash] ls -la",
            {"args": ["-la"], "job_id": "j1", "pending_id": "c_input"},
            {
                "name": "bash",
                "detail": "ls -la",
                "job_id": "j1",
                "pending_id": "c_input",
            },
        ),
        ("tool_call", "[bash]", {}, {"name": "bash", "detail": ""}),
        ("tool_call", "plain text", {}, {"name": "unknown", "detail": "plain text"}),
        ("tool_done", "[draw] done", {"result": PICTURE}, {"result": PICTURE}),
        (
            "tool_done",
            "[draw] done",
            {"tool_metadata": {"artifacts": ARTIFACTS}},
            {"tool_metadata": {"artifacts": ARTIFACTS}},
        ),
        (
            "subagent_start",
            "[explore] task",
            {"subagent": "explore", "llm_name": "openai/w@high", "model": "w"},
            {"name": "explore", "llm_name": "openai/w@high", "model": "w"},
        ),
        ("event_queue", "", {"waiting": WAITING}, {"waiting": WAITING}),
        (
            "session_info",
            "Model switched",
            {"max_context": 500, "context_window": 1000},
            {"max_context": 500, "context_window": 1000},
        ),
        (
            "token_usage",
            "[llm] tokens",
            {"totals": {"total": 530}, "context_tokens": 10},
            {"totals": {"total": 530}, "context_tokens": 10},
        ),
        (
            "compact_complete",
            "[compact] done",
            {"context_tokens": 0},
            {"context_tokens": 0},
        ),
        (
            "assistant_reasoning",
            "turn 2",
            {"_kt_assistant_segments": [{"type": "text", "text": "answer"}]},
            {"_kt_assistant_segments": [{"type": "text", "text": "answer"}]},
        ),
    ],
)
def test_what_a_client_learns_of_an_activity(kind, detail, metadata, sent):
    stream, frames = _stream()
    given = {**metadata, "of_no_use": "x"}
    stream.on_activity_with_metadata(kind, detail, given)
    frame = frames()[0]
    assert {key: frame.get(key) for key in sent} == sent
    assert (frame["type"], frame["activity_type"]) == ("activity", kind)
    assert (frame["source"], "of_no_use" in frame) == ("src", False)


def test_a_long_output_is_sent_as_its_preview():
    stream, frames = _stream()
    full = "x" * 200_000
    stream.on_activity_with_metadata(
        "tool_done", "[bash] big", {"output": full, "output_preview": full[:5000]}
    )
    activity, own = frames()
    assert own["type"] == "tool_done"
    assert activity["output"] == own["output"] == full[:5000]


def test_a_wait_for_the_lock_reaches_the_page_with_the_job_that_holds_it():
    q: asyncio.Queue = asyncio.Queue()
    so = StreamOutput("src", q, [])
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


@pytest.mark.parametrize(
    "event, sent",
    [
        (OutputEvent(type="text", content="hi"), {"type": "text", "content": "hi"}),
        (OutputEvent(type="text", content=""), None),
        (OutputEvent(type="resume_batch"), None),
        # The history has these; the text of the answer was already streamed.
        (OutputEvent(type="assistant_message", payload={"message": {}}), None),
        (OutputEvent(type="user_input", content="hi"), None),
        (
            OutputEvent(type="processing_start", payload={"request_id": "regen-1"}),
            {"type": "processing_start", "request_id": "regen-1"},
        ),
        (
            OutputEvent(
                type="assistant_image",
                payload={"url": "http://x", "detail": "auto", "source_type": "model"},
            ),
            {"type": "image", "url": "http://x", "meta": {"source_type": "model"}},
        ),
        (
            OutputEvent(type="custom", content="[a] b", payload={"args": ["x"]}),
            {"type": "activity", "activity_type": "custom", "args": ["x"]},
        ),
    ],
)
async def test_what_a_client_gets_of_an_event(event, sent):
    stream, frames = _stream()
    await stream.emit(event)
    got = frames()
    if sent is None:
        assert got == []
        return
    assert {key: got[0].get(key) for key in sent} == sent
    assert got[0]["source"] == "src"


async def test_user_input_reaches_other_clients_but_not_its_sender():
    own: set[str] = {"p1"}
    sender_q, watcher_q = asyncio.Queue(), asyncio.Queue()
    sender = StreamOutput("src", sender_q, [], own_inputs=own)
    watcher = StreamOutput("src", watcher_q, [])
    event = OutputEvent(
        type="user_input",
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


@pytest.mark.parametrize("kind", ["ask_text", "confirm", "progress", "card"])
async def test_the_older_kinds_go_out_as_widgets(kind):
    stream, frames = _stream()
    router = OutputRouter(stream)
    options = {"interactive": True, "surface": "modal", "timeout_s": 10}
    await router.emit(
        OutputEvent(type=kind, id="e1", payload={"prompt": "?", "value": 1}, **options)
    )
    await router.emit(OutputEvent(type=kind, update_target="e1", payload={"value": 2}))
    await router.emit(OutputEvent(type="ui_supersede", payload={"event_id": "e1"}))
    first, second, last = frames()
    assert (first["type"], first["event_id"]) == ("widget", "e1")
    assert {key: first[key] for key in options} == options
    assert first["payload"]["renderer"] == f"kt.{kind}"
    assert first["payload"]["spec"] == {"prompt": "?", "value": 1}
    assert second["update_target"] == "e1"
    assert second["payload"]["spec"] == {"prompt": "?", "value": 2}
    assert (last["type"], last["event_id"]) == ("widget_close", "e1")


def _agent(turn, branch, jobs=()):
    return SimpleNamespace(
        _turn_index=turn, _branch_id=branch, _turn_dispatched_bg=set(jobs)
    )


@pytest.mark.parametrize(
    "agent, place",
    [(_agent(3, 2), (3, 2)), (_agent(0, 0), (None, None)), (None, (None, None))],
)
async def test_frames_name_the_turn_and_the_branch_they_belong_to(agent, place):
    """Without it a client shows a new answer in the branch it looks at."""
    stream, frames = _stream(agent)
    await stream.write_stream("chunk")
    await stream.on_processing_start()
    stream.on_activity("tool_call", "[bash] ls")
    got = frames()
    assert {(f.get("turn_index"), f.get("branch_id")) for f in got} == {place}
    # What says itself where it belongs stays there.
    stream.on_activity_with_metadata("tool_done", "", {"turn_index": 9, "branch_id": 5})
    assert (frames()[0]["turn_index"], frames()) == (9, [])


@pytest.mark.parametrize("jobs", [["job_1"], []])
async def test_a_turn_that_waits_for_its_jobs_is_not_told_as_complete(jobs):
    stream, frames = _stream(_agent(1, 1, jobs))
    await stream.on_processing_start()
    await stream.on_processing_end()
    await stream.emit(OutputEvent(type="processing_end"))
    flags = [frame.get("awaiting_background", False) for frame in frames()]
    assert flags == [False, bool(jobs), bool(jobs)]


async def test_the_frames_kept_for_later_clients_are_bounded():
    log = es_mod.get_event_log("ringtest:creature")
    try:
        out = StreamOutput("creature", asyncio.Queue(), log)
        for i in range(es_mod._EVENT_LOG_MAX + 50):
            await out.write(f"c{i}")
        assert len(log) == es_mod._EVENT_LOG_MAX
        assert (log[0]["content"], log[-1]["content"]) == ("c50", f"c{i}")
    finally:
        es_mod._event_logs.pop("ringtest:creature", None)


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

    async def test_widget_frames(self):
        q, log = asyncio.Queue(), []
        so = StreamOutput("src", q, log)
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
