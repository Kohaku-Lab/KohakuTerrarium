"""Unit tests for :mod:`kohakuterrarium.llm.stream.closing`, and that who reads a model's
answer closes it when it stops early."""

import gc
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.stream.closing import closed_after
from tests.helpers.models.fake_model_server import fake_model_server


async def _pieces():
    yield "a"
    yield "b"


class _SdkStream:
    def __init__(self, error=None):
        self.closed, self.error = 0, error

    async def close(self):
        self.closed += 1
        if self.error:
            raise self.error


async def test_a_generator_left_early_is_closed():
    async with closed_after(_pieces()) as stream:
        assert await anext(stream) == "a"
    with pytest.raises(StopAsyncIteration):
        await anext(stream)


async def test_an_sdk_stream_is_closed_and_its_trouble_stays_out_of_the_answer():
    stream = _SdkStream(OSError("gone"))
    async with closed_after(stream):
        pass
    assert stream.closed == 1
    with pytest.raises(ValueError, match="of the reader"):
        async with closed_after(stream):
            raise ValueError("of the reader")
    assert stream.closed == 2
    async with closed_after(object()):
        pass


class _Events(_SdkStream):
    """An answer of Anthropic that goes on after its first words."""

    async def __aiter__(self):
        for text in ("a", "b"):
            delta = SimpleNamespace(type="text_delta", text=text)
            yield SimpleNamespace(type="content_block_delta", index=0, delta=delta)


@pytest.mark.real_llm_provider
async def test_an_anthropic_answer_left_early_is_closed(monkeypatch):
    provider, events = AnthropicProvider(api_key="k", model="m"), _Events()
    client = SimpleNamespace(messages=SimpleNamespace(create=AsyncMock()))
    client.messages.create.return_value = events
    monkeypatch.setattr(provider, "_open_client", lambda: client)
    async with closed_after(provider.chat([{"role": "user", "content": "hi"}])) as got:
        assert await anext(got) == "a" and not events.closed
    assert events.closed == 1


@pytest.mark.real_llm_provider
async def test_an_openai_answer_left_early_gives_its_connection_back():
    with fake_model_server() as fake:
        provider = OpenAIProvider(api_key="k", base_url=fake.base_url, model="m")
        ask = [{"role": "user", "content": "hi"}]
        async with closed_after(provider.chat(ask)) as answer:
            assert await anext(answer) == fake.reply
            (response,) = _open_responses()
        assert response.is_closed
        await provider.close()


def _open_responses():
    """The HTTP responses of this process that are still being read."""
    return [
        o
        for o in gc.get_objects()
        if type(o).__name__ == "Response" and getattr(o, "is_closed", True) is False
    ]
