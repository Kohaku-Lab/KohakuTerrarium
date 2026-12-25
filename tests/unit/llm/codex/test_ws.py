"""The turns of the Codex provider over a WebSocket, and when they go over HTTP."""

import base64
import inspect
import io
import json
import random

import pytest
from openai.resources.responses import AsyncResponses
from openai.types.responses import ResponseUsage
from PIL import Image
from websockets import serve
from websockets.exceptions import ConnectionClosedError
from websockets.frames import Close

from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.codex.format import fix_tool_call_pairing, to_responses_input
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.responses.ws import ResponsesWSError
from kohakuterrarium.llm.stream.tool_progress import observe_tool_call_progress
from tests.helpers.models.response_socket import (
    MESSAGES,
    Ev,
    called,
    completed,
    over_ws,
    said,
    turn,
)

pytestmark = pytest.mark.real_llm_provider


def on_socket(*scripts, **settings):
    """A provider, its client and the socket that reads one script for each turn."""
    provider = CodexOAuthProvider(
        **{
            "model": "m",
            "api_key": "sk",
            "base_url": "https://h/v1",
            "reasoning_effort": "low",
            "extra_body": {"websocket_mode": True},
            **settings,
        }
    )
    client, socket = over_ws(provider, *scripts)
    return provider, client, socket


async def test_an_event_of_more_than_one_mib_arrives_through_the_real_sdk():
    text, asked = "x" * (1024 * 1024 + 1), []

    async def respond(socket):
        asked.append(json.loads(await socket.recv()))
        end = {"type": "response.completed", "response": {"id": "r", "output": []}}
        for event in ({"type": "response.output_text.delta", "delta": text}, end):
            await socket.send(json.dumps(event))
        await socket.wait_closed()

    async with serve(respond, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        provider = CodexOAuthProvider(
            api_key="test",
            model="test",
            base_url=f"http://127.0.0.1:{port}/v1",
            websocket_mode=True,
        )
        try:
            assert await turn(provider) == [text]
        finally:
            await provider.close()
    assert [request["type"] for request in asked] == ["response.create"]


async def test_what_is_sent_and_what_is_kept_of_the_answer():
    usage = ResponseUsage.model_validate(
        {
            "input_tokens": 95,
            "input_tokens_details": {"cached_tokens": 64, "cache_write_tokens": 0},
            "output_tokens": 40,
            "output_tokens_details": {"reasoning_tokens": 21},
            "total_tokens": 135,
        }
    )
    provider, client, socket = on_socket(
        [
            said("think 1", "reasoning_text"),
            said("hello"),
            called("t"),
            said("think 2", "reasoning_text"),
            completed(usage=usage),
        ],
        extra_body={"websocket_mode": True, "reasoning": {"mode": "pro"}},
    )
    tool = ToolSchema(name="book", description="Book.", parameters={"type": "object"})
    assert await turn(provider, tools=[tool]) == ["hello"]
    [sent] = socket.sent
    assert (sent["model"], sent["instructions"]) == ("m", "SYS")
    assert sent["store"] is False and "websocket_mode" not in sent
    assert sent["reasoning"] == {"effort": "low", "mode": "pro"}
    assert sent["tools"] == [
        {
            "type": "function",
            "name": "book",
            "description": "Book.",
            "parameters": {"type": "object"},
            "strict": False,
        }
    ]
    assert client.over_http is None
    inspect.signature(AsyncResponses.connect).bind(None, **client.connect_kwargs)
    assert [call.name for call in provider.last_tool_calls] == ["t"]
    assert provider.last_usage == {
        "prompt_tokens": 95,
        "completion_tokens": 40,
        "total_tokens": 135,
        "cached_tokens": 64,
        "reasoning_tokens": 21,
    }
    assert provider.last_assistant_extra_fields == {
        "reasoning_content": "think 1think 2",
        "_kt_assistant_segments": [
            {"type": "reasoning", "source": "responses_text", "text": "think 1"},
            {"type": "text", "text": "hello"},
            {"type": "tool_call_ref", "call_id": "t"},
            {"type": "reasoning", "source": "responses_text", "text": "think 2"},
        ],
    }


@pytest.mark.parametrize("websocket", [True, False])
async def test_a_call_is_reported_while_it_is_written(websocket):
    raw = json.dumps({"kind": "page", "content": "<p>" + "x" * 5000})
    item = Ev(type="function_call", call_id="c", name="canvas", arguments="")
    script = [Ev(type="response.output_item.added", output_index=1, item=item)]
    for at in range(0, len(raw), 1500):
        script.append(said(raw[at : at + 1500], "function_call_arguments"))
        script[-1].output_index = 1
    script.append(completed())
    provider, client, _ = on_socket(script, extra_body={"websocket_mode": websocket})

    async def create(**_request):
        async def events():
            for event in script:
                yield event

        return events()

    if not websocket:
        client.responses.create = create
    seen = []

    async def record(report):
        seen.append(report)

    with observe_tool_call_progress(record, lambda name: name == "canvas"):
        await turn(provider)
    assert len(seen) >= 2 and {one["name"] for one in seen} == {"canvas"}
    assert all(raw.startswith(one["arguments"]) for one in seen)
    assert seen[-1]["chars"] >= 3000


@pytest.mark.parametrize("edit", [None, "text", "reasoning", "tool", "missing"])
async def test_only_what_is_new_is_sent_unless_the_answer_was_edited(edit):
    provider, _, socket = on_socket(
        [said("plan", "reasoning_text"), said("answer"), called("c1"), completed("r1")],
        [completed("r2")],
        model="deepseek-v4.1",
    )
    messages = [{"role": "user", "content": "hi"}]
    await turn(provider, messages)
    function = {"name": "c1", "arguments": "{}"}
    answered = {
        "role": "assistant",
        "content": "edited" if edit == "text" else "answer",
        "reasoning_content": "edited" if edit == "reasoning" else "plan",
        "tool_calls": [{"id": "c1", "type": "function", "function": function}],
    }
    if edit == "tool":
        function["arguments"] = '{"changed":true}'
    new = [
        {"role": "tool", "tool_call_id": "c1", "content": "result"},
        {"role": "user", "content": "next"},
    ]
    history = [*messages, *([] if edit == "missing" else [answered]), *new]
    await turn(provider, history)
    sent = socket.sent[1]
    if edit is None:
        assert sent["previous_response_id"] == "r1"
        assert sent["input"] == to_responses_input(new, model=provider.model)
    else:
        assert "previous_response_id" not in sent
        whole = to_responses_input(history, model=provider.model)
        assert sent["input"] == fix_tool_call_pairing(whole)


async def test_a_model_changed_during_the_answer_gets_the_whole_history():
    provider, _, socket = on_socket(
        [said("plan", "reasoning_text"), said("answer"), completed("r1")],
        [completed("r2")],
        model="deepseek-v4.1",
    )
    async for _ in provider.chat(MESSAGES):
        provider.model = "gpt-x"
    answered = {"role": "assistant", "content": "answer", "reasoning_content": "plan"}
    await turn(provider, [*MESSAGES, answered, {"role": "user", "content": "next"}])
    assert "previous_response_id" not in socket.sent[1]


async def test_a_sibling_and_a_fork_have_a_socket_of_their_own():
    provider, client, socket = on_socket(*([completed(f"r{i}")] for i in range(3)))
    await turn(provider)
    await turn(provider.with_model("m2"))
    fork = provider.fork()
    await turn(fork)
    assert client.connect_calls == 3
    assert [sent["model"] for sent in socket.sent] == ["m", "m2", "m"]
    assert not any("previous_response_id" in sent for sent in socket.sent)
    await fork.close()
    assert provider._client is client


class TestOverHttpInstead:
    async def test_after_three_failures_the_socket_is_not_tried_again(self):
        provider, client, _ = on_socket()
        client.connect_exc = ConnectionError("no ws upgrade")
        tried = []
        for _ in range(4):
            client.over_http = None
            await turn(provider)
            assert client.over_http["model"] == "m"
            tried.append(client.connect_calls)
        assert tried[0] < tried[1] < tried[2] == tried[3]

    async def test_a_turn_that_may_have_run_is_not_sent_over_http(self):
        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
        lost = TimeoutError("invalid image while reading")
        provider, client, socket = on_socket([lost], [lost])
        repairs = []
        provider.on_context_repair(repairs.append)
        with pytest.raises(ResponsesWSError):
            await turn(provider, [{"role": "user", "content": [image]}])
        assert len(socket.sent) == 2 and socket.closed
        assert client.over_http is None and repairs == []

    async def test_a_turn_too_big_for_the_socket_until_the_conversation_is_short(self):
        too_big = ConnectionClosedError(Close(1009, "message too big"), None)
        provider, client, socket = on_socket([too_big])
        big = [{"role": "user", "content": "x" * 5000}]
        for _ in range(2):
            client.over_http = None
            assert await turn(provider, big) == []
            assert client.over_http is not None and len(socket.sent) == 1
        client.over_http = None
        socket.scripts = [[completed("r9")]]
        await turn(provider)
        assert client.over_http is None and len(socket.sent) == 2

    async def test_images_too_big_for_both_are_made_smaller_for_the_next_turns(self):
        too_big = ConnectionClosedError(Close(1009, "message too big"), None)
        provider, client, socket = on_socket([too_big], [said("ok"), completed()])
        limit, sizes, repairs = 1_200_000, [], []
        create = client.responses.create

        async def guarded(**kwargs):
            sizes.append(len(json.dumps(kwargs["input"]).encode()))
            if sizes[-1] > limit:
                raise PayloadTooLarge("Error code: 413 - Payload Too Large")
            return await create(**kwargs)

        client.responses.create = guarded
        provider.on_context_repair(repairs.append)
        images = [noise_image(seed) for seed in range(3)]
        assert await turn(provider, [{"role": "user", "content": images}]) == ["ok"]
        assert sizes[0] > limit and len(socket.sent) == 2
        refit = len(json.dumps(socket.sent[1]["input"]).encode())
        ceiling = provider.request_ceiling()
        assert refit <= ceiling.max_bytes < sizes[0]
        assert repairs == []
        assert provider.fork().request_ceiling() is ceiling
        assert provider.with_model("m2").request_ceiling() is ceiling


class PayloadTooLarge(Exception):
    status_code = 413


def noise_image(seed):
    pixels = random.Random(seed).randbytes(700 * 700 * 3)
    stream = io.BytesIO()
    Image.frombytes("RGB", (700, 700), pixels).save(stream, "PNG")
    data = base64.b64encode(stream.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


async def test_a_refused_image_is_left_out_and_the_model_is_told():
    error = Ev(code="invalid_image", message="Invalid image: unsupported", status=400)
    provider, _, socket = on_socket(
        [Ev(type="error", error=error)], [said("ok"), completed()]
    )
    repairs = []
    provider.on_context_repair(repairs.append)
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
    content = [{"type": "text", "text": "see"}, image]
    assert await turn(provider, [{"role": "user", "content": content}]) == ["ok"]
    [_, again] = socket.sent
    parts = again["input"][0]["content"]
    assert [part["type"] for part in parts] == ["input_text", "input_text"]
    assert "Invalid image" in parts[1]["text"]
    assert [(r.kind, r.scope) for r in repairs] == [("strip_media", "newest")]
    assert content[1] is image
