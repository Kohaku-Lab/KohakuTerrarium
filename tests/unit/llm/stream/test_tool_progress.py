"""``llm/stream/tool_progress.py``: how far a call is while the model writes it."""

import asyncio
import json
from collections import deque
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.controller.controller import Controller, ControllerConfig
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.stream.tool_progress import (
    ToolCallProgress,
    observe_tool_call_progress,
)
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from tests.helpers.anthropic_stream import anthropic_provider
from tests.helpers.chat_answers import attach_transport, sse

pytestmark = pytest.mark.real_llm_provider


def _recorder():
    seen = []

    async def record(payload):
        seen.append(payload)

    return seen, record


class TestThrottle:
    async def test_reports_name_then_every_step_and_a_new_name(self):
        seen, record = _recorder()
        progress = ToolCallProgress(step=100)
        with observe_tool_call_progress(record):
            await progress.update(0, "", 10)
            await progress.update(0, "canvas", 10)
            await progress.update(0, "canvas", 90)
            await progress.update(0, "canvas", 110)
            await progress.update(1, "read", 5)
        assert seen == [
            {"index": 0, "name": "canvas", "chars": 10},
            {"index": 0, "name": "canvas", "chars": 110},
            {"index": 1, "name": "read", "chars": 5},
        ]

    async def test_text_comes_often_only_for_the_tools_that_show_it(self):
        seen, record = _recorder()
        now = [10.0]
        progress = ToolCallProgress(step=100, clock=lambda: now[0])

        async def grow(name, *sizes):
            for size in sizes:
                now[0] += 0.1
                await progress.update(0, name, size, lambda: "x" * size)

        with observe_tool_call_progress(record, {"canvas"}.__contains__):
            await grow("canvas", 1, 2, 3, 3, 3, 4, 200)
            await grow("write", 1, 2, 3, 4, 5)
            await grow("write", 0)
        assert [(p["name"], p["chars"], p.get("arguments")) for p in seen] == [
            ("canvas", 1, "x"),
            ("canvas", 3, "xxx"),
            ("canvas", 4, "xxxx"),
            ("canvas", 200, "x" * 200),
            ("write", 1, None),
            ("write", 0, None),
        ]

    async def test_only_the_observing_task_hears_reports(self):
        seen, record = _recorder()
        with observe_tool_call_progress(record):
            await asyncio.create_task(ToolCallProgress().update(0, "x", 1))
        await ToolCallProgress().update(0, "x", 1)
        assert seen == []

    async def test_a_failing_observer_does_not_break_the_stream(self):
        async def boom(payload):
            raise RuntimeError("observer down")

        with observe_tool_call_progress(boom):
            await ToolCallProgress().update(0, "x", 1)


def canvas_call(*pieces):
    """The chunks of a call whose arguments come in these pieces."""
    head = {"id": "r", "object": "chat.completion.chunk", "created": 0, "model": "m"}
    fields = [{"id": "c1", "function": {"name": "canvas"}}]
    fields += [{"function": {"arguments": piece}} for piece in pieces]
    for field in fields:
        delta = {"tool_calls": [{"index": 0, **field}]}
        yield {**head, "choices": [{"index": 0, "delta": delta}]}


async def answering(*events):
    provider = OpenAIProvider(api_key="sk-test", model="gpt-x")
    await attach_transport(provider, lambda _request: sse(*events))
    return provider


ASK = [{"role": "user", "content": "q"}]


async def test_a_chat_answer_reports_how_much_of_the_call_is_there():
    provider = await answering(*canvas_call(*["x" * 1000] * 5))
    seen, record = _recorder()
    with observe_tool_call_progress(record):
        _ = [part async for part in provider.chat(ASK)]
    assert [(p["name"], p["chars"]) for p in seen] == [("canvas", 0), ("canvas", 3000)]


async def test_an_answer_of_anthropic_reports_it_too():
    call = {"type": "tool_use", "id": "t1", "name": "canvas", "input": {"a": "y" * 90}}
    provider = anthropic_provider("claude-sonnet-4-6", outcome={"content": [call]})
    seen, record = _recorder()
    with observe_tool_call_progress(record, {"canvas"}.__contains__):
        _ = [part async for part in provider.chat(ASK)]
    whole = json.dumps(call["input"])
    assert (seen[-1]["name"], seen[-1]["arguments"]) == ("canvas", whole)


async def test_progress_reaches_the_page_and_is_never_recorded(tmp_path):
    provider = await answering(*canvas_call("z" * 2500, "z" * 2000))
    queue, log = asyncio.Queue(), deque()
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        controller = Controller(provider, ControllerConfig(), registry=Registry())
        agent = SimpleNamespace(_turn_index=1, _branch_id=1)
        router = OutputRouter(StreamOutput("w", queue, log, agent=agent))
        router.add_secondary(SessionOutput("w", store, None))
        controller.output_router = router
        async for _ in controller._run_native_completion(ASK, []):
            pass
        frames = []
        while not queue.empty():
            frames.append(queue.get_nowait())
        progress = [f for f in frames if f["type"] == "tool_args_progress"]
        assert [(f["name"], f["chars"]) for f in progress] == [
            ("canvas", 0),
            ("canvas", 2500),
        ]
        assert all(f["type"] != "activity" for f in frames)
        kept = [*store.get_events("w"), *log]
        assert not any(e.get("type") == "tool_args_progress" for e in kept)
    finally:
        store.close()
