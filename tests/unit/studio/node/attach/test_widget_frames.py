"""What clients send of the widgets they show, and what comes of it."""

import asyncio
import errno
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.kt_ui.inline_state import InlineUiStates, block_ids
from kohakuterrarium.builtins.tools.view.adjust import AdjustViewTool
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.modules.output.widgets.service import WidgetRecord
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.studio.node.attach.widget_frames import (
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


INLINE = '<ui><state n={1}/><number bind="n"/></ui>'
((BLOCK, _),) = block_ids(INLINE)
PLACE = {"ui_turn": 1, "ui_branch": 1, "block": BLOCK}


@pytest.mark.parametrize(
    "kind, frame, status",
    [
        ("widget_msg", {"name": "go"}, None),
        ("widget_msg", {"event_id": "w1", "name": 3}, "unknown"),
        ("widget_state", {"state": {}}, None),
        ("widget_state", {"event_id": "w1", "state": "x"}, "dropped"),
        ("widget_state", {"event_id": "gone", "state": {}}, "unknown"),
        ("inline_ui_state", {**PLACE, "block": "gone.0", "state": {}}, "unknown"),
        ("inline_ui_state", {**PLACE, "state": {"x": 1}}, "dropped"),
    ],
)
async def test_a_frame_that_makes_no_sense_changes_nothing(kind, frame, status):
    agent, sent = _Agent(), []
    messages = [SimpleNamespace(role="assistant", content=INLINE)]
    agent.controller = SimpleNamespace(
        conversation=SimpleNamespace(get_messages=lambda: messages)
    )
    router = agent.output_router
    router.inline_ui = InlineUiStates(router)
    router.inline_ui.bind_agent(agent)
    handle_widget_frame(kind, frame, agent, None, "alice", sent.append)
    await router.widgets.drain()
    assert [one["status"] for one in sent] == ([status] if status else [])
    assert agent.injected == [] and not router.widgets.registry.get("w1").state
    assert not router.inline_ui.get(1, 1, BLOCK)


@pytest.mark.parametrize("said, taken", [("evil", "renderer"), ("app", "app")])
async def test_only_an_app_speaks_as_one(said, taken):
    agent, sent = _Agent(), []
    frame = {"event_id": "w1", "name": "go", "data": "no map", "origin": said}
    handle_widget_msg(frame, agent, "alice", sent.append)
    await agent.output_router.widgets.drain()
    (event,) = agent.injected
    assert (event.context["origin"], event.context["data"]) == (taken, {})
    assert sent[0]["status"] == "accepted"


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
    assert agent.output_router.widgets.find("w1").state == {"a": 1}
    assert [(s["status"], s["confirm"]) for s in sent] == (
        [] if full else [("accepted", "c1")]
    )


class _ViewAgent:
    """An agent in a turn that began in one of its two attached web windows."""

    def __init__(self):
        self.injected = []
        self.session_store = None
        self.config = SimpleNamespace(name="alice")
        window = {"page": "p_a", "message": 1, "can": {"tab": ["chat", "graph"]}}
        self.turn_inputs = (
            create_user_input_event("the graph", viewing={"window": window}),
        )
        self.output_router = OutputRouter(OutputRecorder())
        self.output_router.widgets.bind_agent(self)

    async def inject_event(self, event):
        self.injected.append(event)


async def _next_view_frame(queue):
    while True:
        frame = await asyncio.wait_for(queue.get(), 30)
        payload = frame.get("payload") or {}
        if (
            frame.get("type") == "widget"
            and "update_target" not in frame
            and payload.get("renderer") == "kt.view"
        ):
            return frame


async def test_every_window_hears_of_a_view_change_and_one_answer_counts():
    agent = _ViewAgent()
    queues = {name: asyncio.Queue() for name in ("a", "b")}
    outputs = {
        name: StreamOutput(name, queue, agent=agent) for name, queue in queues.items()
    }
    for output in outputs.values():
        agent.output_router.add_secondary(output)
        apply_client_hello({"renderers": {"kt.view": 2}}, [output])
    acks = {"a": [], "b": []}
    ctx = ToolContext(agent_name="alice", session=None, working_dir=".", agent=agent)

    def answer(name, frame, outcome):
        data = {"outcome": outcome, "shows": {"tab": "graph"}}
        handle_widget_msg(
            {"event_id": frame["event_id"], "name": "view", "data": data},
            agent,
            name,
            acks[name].append,
        )

    change = {"change": "tab", "to": "graph"}
    call = asyncio.create_task(AdjustViewTool()._execute(change, ctx))
    frame_a = await _next_view_frame(queues["a"])
    frame_b = await _next_view_frame(queues["b"])
    assert frame_a["event_id"] == frame_b["event_id"]
    # The page of the window that wrote is named, so that the other one leaves it alone.
    assert frame_a["payload"]["spec"]["page"] == "p_a"
    answer("a", frame_a, "changed")
    answer("b", frame_b, "unknown")
    result = await asyncio.wait_for(call, 30)
    answer("b", frame_b, "unknown")
    await agent.output_router.widgets.drain()

    assert result.output.startswith("Done: tab is graph.")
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
