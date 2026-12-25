"""Unit tests for :mod:`kohakuterrarium.studio.node.attach.widget_frames`."""

import asyncio
import errno
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.kt_ui.inline_state import InlineUiStates, block_ids
from kohakuterrarium.builtins.tools.view.adjust import AdjustViewTool
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.widgets.service import WidgetRecord
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.node.attach.widget_frames import (
    WIDGET_CLIENT_FRAMES,
    apply_client_hello,
    handle_widget_frame,
    handle_widget_msg,
    handle_widget_state,
)
from kohakuterrarium.testing.output import OutputRecorder
from tests.helpers.waiting import wait_until


class _Agent:
    def __init__(self):
        self.injected = []
        self.session_store = None
        self.config = SimpleNamespace(name="alice")
        self.output_router = OutputRouter(OutputRecorder())
        self.output_router.widgets.bind_agent(self)
        self.output_router.widgets.registry.add(
            WidgetRecord(widget_id="w1", renderer="kt.ui")
        )

    async def inject_event(self, event):
        self.injected.append(event)


def test_hello_reaches_every_stream_output_and_tolerates_bad_maps():
    a = StreamOutput("a", asyncio.Queue())
    b = StreamOutput("b", asyncio.Queue())
    apply_client_hello({"renderers": {"kt.app": 1}}, [a, b, object()])
    assert a.ui_renderers() == b.ui_renderers() == {"kt.app": 1}
    apply_client_hello({"renderers": ["kt.app"]}, [a])
    assert a.ui_renderers() == {}


async def test_a_pearl_version_reaches_the_client_without_the_pages_data():
    queue = asyncio.Queue()
    stream = StreamOutput("alice", queue)
    version = new_version(
        "w1", "page", "Plan", "apps/docs/x.html", media_type="text/html", data={"n": 1}
    )
    await stream.on_widget(
        OutputEvent(type="pearl_version", id=version["version_id"], payload=version)
    )
    frame = queue.get_nowait()
    assert frame["type"] == "pearl_version" and frame["source"] == "alice"
    assert frame["version_id"] == version["version_id"] and frame["title"] == "Plan"
    assert "data" not in frame


async def test_message_routes_to_agent_and_acks():
    agent = _Agent()
    sent = []
    handle_widget_msg(
        {"event_id": "w1", "name": "go", "data": {"x": 1}, "origin": "app", "ts": 5},
        agent,
        "alice",
        sent.append,
    )
    await agent.output_router.widgets.drain()
    assert sent[0]["type"] == "widget_ack" and sent[0]["kind"] == "message"
    assert sent[0]["status"] == "accepted" and sent[0]["source"] == "alice"
    (event,) = agent.injected
    assert event.context["origin"] == "app" and event.context["data"] == {"x": 1}


async def test_message_edge_cases():
    agent = _Agent()
    sent = []
    handle_widget_msg({"name": "go"}, agent, "alice", sent.append)
    assert sent == [], "no event id, no ack"
    handle_widget_msg({"event_id": "w1", "name": 3}, agent, "alice", sent.append)
    handle_widget_msg(
        {"event_id": "w1", "name": "go"}, SimpleNamespace(), "x", sent.append
    )
    handle_widget_msg(
        {"event_id": "w1", "name": "go", "data": "notadict", "origin": "evil"},
        agent,
        "alice",
        sent.append,
    )
    await agent.output_router.widgets.drain()
    assert [s["status"] for s in sent] == ["unknown", "unknown", "accepted"]
    assert agent.injected[0].context["origin"] == "renderer"
    assert agent.injected[0].context["data"] == {}


@pytest.mark.parametrize("full", [False, True])
async def test_a_state_is_confirmed_only_when_the_session_has_it(full):
    agent, sent, done = _Agent(), [], []

    def flush():
        done.append(list(sent))
        if full:
            raise OSError(errno.ENOSPC, "No space left")

    async def run(fn, *args):
        return fn(*args)

    agent.session_store = SimpleNamespace(run=run, flush=flush, path="x.kohakutr")
    frame = {"event_id": "w1", "state": {"a": 1}, "confirm": "c1"}
    handle_widget_state(frame, agent, None, "alice", sent.append)
    await wait_until(lambda: done and (full or sent))
    assert done == [[]]
    assert [(s["status"], s["confirm"]) for s in sent] == (
        [] if full else [("accepted", "c1")]
    )


async def test_state_acks_only_failures_and_skips_the_source():
    agent = _Agent()
    source = StreamOutput("src", asyncio.Queue())
    agent.output_router.add_secondary(source)
    sent = []
    handle_widget_state(
        {"event_id": "w1", "state": {"a": 1}}, agent, source, "alice", sent.append
    )
    handle_widget_state(
        {"event_id": "w1", "state": "x"}, agent, source, "alice", sent.append
    )
    handle_widget_state(
        {"event_id": "w9", "state": {}}, agent, source, "alice", sent.append
    )
    handle_widget_state(
        {"event_id": "w1", "state": {}}, SimpleNamespace(), None, "x", sent.append
    )
    handle_widget_state({"state": {}}, agent, source, "alice", sent.append)
    await agent.output_router.widgets.drain()
    assert [(s["kind"], s["status"]) for s in sent] == [
        ("state", "dropped"),
        ("state", "unknown"),
        ("state", "unknown"),
    ]
    assert agent.output_router.widgets.registry.get("w1").state == {"a": 1}
    assert source._q.empty(), "the sending client gets no echo"


class _Message:
    role = "assistant"
    content = '<ui><state n={1}/><number bind="n"/></ui>'


async def test_inline_ui_state_frames_merge_broadcast_and_ack_failures():
    agent = _Agent()
    agent.controller = SimpleNamespace(
        conversation=SimpleNamespace(get_messages=lambda: [_Message()])
    )
    agent.output_router.inline_ui = InlineUiStates(agent.output_router)
    agent.output_router.inline_ui.bind_agent(agent)
    source = StreamOutput("src", asyncio.Queue())
    other = StreamOutput("other", asyncio.Queue())
    agent.output_router.add_secondary(source)
    agent.output_router.add_secondary(other)
    ((block, _),) = block_ids(_Message.content)
    frame = {"ui_turn": 1, "ui_branch": 1, "block": block, "state": {"n": 4}}
    sent = []
    assert "inline_ui_state" in WIDGET_CLIENT_FRAMES
    handle_widget_frame("inline_ui_state", frame, agent, source, "alice", sent.append)
    handle_widget_frame(
        "inline_ui_state",
        {**frame, "block": "deadbeef.0"},
        agent,
        source,
        "alice",
        sent.append,
    )
    handle_widget_frame(
        "inline_ui_state",
        {**frame, "state": {"x": 1}},
        agent,
        source,
        "alice",
        sent.append,
    )
    handle_widget_frame(
        "inline_ui_state", frame, SimpleNamespace(), None, "x", sent.append
    )
    await asyncio.sleep(0)
    assert [(s["kind"], s["status"], s["event_id"]) for s in sent] == [
        ("inline_ui_state", "unknown", "1:1:deadbeef.0"),
        ("inline_ui_state", "dropped", f"1:1:{block}"),
        ("inline_ui_state", "unknown", f"1:1:{block}"),
    ]
    assert agent.output_router.inline_ui.get(1, 1, block) == {"n": 4}
    assert source._q.empty(), "the sending client gets no echo"
    forwarded = other._q.get_nowait()
    assert forwarded["source"] == "other"
    assert {
        k: forwarded[k] for k in ("type", "ui_turn", "ui_branch", "block", "state")
    } == {
        "type": "inline_ui_state",
        "ui_turn": 1,
        "ui_branch": 1,
        "block": block,
        "state": {"n": 4},
    }


class _ViewAgent:
    """An agent with a fresh input in its turn and two attached web windows."""

    def __init__(self):
        self.injected = []
        self.session_store = None
        self.config = SimpleNamespace(name="alice")
        self.turn_input_ids = ("web-a-1",)
        self.output_router = OutputRouter(OutputRecorder())
        self.output_router.widgets.bind_agent(self)

    async def inject_event(self, event):
        self.injected.append(event)


async def _next_view_frame(queue):
    while True:
        frame = await asyncio.wait_for(queue.get(), 10)
        payload = frame.get("payload") or {}
        if (
            frame.get("type") == "widget"
            and "update_target" not in frame
            and payload.get("renderer") == "kt.view"
        ):
            return frame


async def test_two_windows_get_the_proposal_and_only_the_first_answer_counts():
    agent = _ViewAgent()
    queues = {name: asyncio.Queue() for name in ("a", "b")}
    outputs = {
        name: StreamOutput(name, queue, agent=agent) for name, queue in queues.items()
    }
    for output in outputs.values():
        agent.output_router.add_secondary(output)
        apply_client_hello({"renderers": {"kt.view": 1}}, [output])
    acks = {"a": [], "b": []}
    applied = {"outcome": "applied", "state": {"errors_only": True}, "revision": 8}
    declined = {"outcome": "cancelled", "state": {"errors_only": False}, "revision": 7}
    ctx = ToolContext(agent_name="alice", session=None, working_dir=".", agent=agent)
    proposal = {
        "view": "session.trace:alice",
        "action": "set_errors_only",
        "args": {"value": True},
        "revision": 7,
    }

    def answer(name, frame, data):
        handle_widget_msg(
            {"event_id": frame["event_id"], "name": "result", "data": data},
            agent,
            name,
            acks[name].append,
        )

    call = asyncio.create_task(AdjustViewTool()._execute(dict(proposal), ctx))
    frame_a = await _next_view_frame(queues["a"])
    frame_b = await _next_view_frame(queues["b"])
    assert frame_a["event_id"] == frame_b["event_id"]
    assert frame_a["payload"]["spec"]["inputs"] == ["web-a-1"]
    answer("a", frame_a, applied)
    answer("b", frame_b, declined)
    result = await asyncio.wait_for(call, 10)
    answer("b", frame_b, declined)
    await agent.output_router.widgets.drain()

    assert result.output.startswith("applied:") and "revision 8" in result.output
    assert [a["status"] for a in acks["a"]] == ["accepted"]
    assert [a["status"] for a in acks["b"]] == ["dropped", "unknown"]
    assert agent.injected == []
    record = agent.output_router.widgets.find(frame_a["event_id"])
    assert record.closed and record.consumers == [] and record.state == {}
    for queue in queues.values():
        frames = []
        while not queue.empty():
            frames.append(queue.get_nowait())
        assert [f["type"] for f in frames if f["type"] == "widget_close"] == [
            "widget_close"
        ]
