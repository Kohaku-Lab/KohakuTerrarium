"""``llm/openai/provider.py``: a streamed answer keeps the order of its parts."""

import pytest

from kohakuterrarium.llm.openai.provider import OpenAIProvider
from tests.helpers.models.chat_answers import attach_transport, sse

pytestmark = pytest.mark.real_llm_provider


def _call(**fields):
    return {"tool_calls": [{"index": 0, **fields}]}


async def test_reasoning_words_and_calls_stay_in_the_order_they_came():
    deltas = [
        {"reasoning_content": "think 1"},
        {"content": "answer 1"},
        _call(id="call_1"),
        _call(function={"name": "read", "arguments": '{"path"'}),
        _call(function={"arguments": ': "a.md"}'}),
        {"reasoning_content": "think 2"},
        {"content": "answer 2"},
    ]
    chunk = {"id": "r", "object": "chat.completion.chunk", "created": 0, "model": "m"}
    events = [{**chunk, "choices": [{"index": 0, "delta": d}]} for d in deltas]
    provider = OpenAIProvider(api_key="sk-test", model="gpt-x")
    await attach_transport(provider, lambda _request: sse(*events))
    messages = [{"role": "user", "content": "q"}]
    shown = [part async for part in provider.chat(messages)]
    await provider.close()
    assert "".join(shown) == "answer 1answer 2"
    [call] = provider.last_tool_calls
    assert (call.id, call.name, call.arguments) == (
        "call_1",
        "read",
        '{"path": "a.md"}',
    )
    assert provider.last_assistant_extra_fields == {
        "reasoning_content": "think 1think 2",
        "_kt_assistant_segments": [
            {"type": "reasoning", "source": "reasoning_content", "text": "think 1"},
            {"type": "text", "text": "answer 1"},
            {"type": "tool_call_ref", "call_id": "call_1"},
            {"type": "reasoning", "source": "reasoning_content", "text": "think 2"},
            {"type": "text", "text": "answer 2"},
        ],
    }
