"""A model of one's own behind the Anthropic API has the context that its server gives."""

import pytest

from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from tests.helpers.models.fake_model_server import Answer
from tests.helpers.models.small_server import small_server

pytestmark = pytest.mark.real_llm_provider


async def test_the_request_and_its_answer_fit_into_the_context():
    with small_server("vllm", 8_192, lambda seen: Answer("Hello.")) as server:
        llm = AnthropicProvider(
            api_key="any",
            model=server.name,
            base_url=server.base_url.removesuffix("/v1"),
            max_tokens=8_192,
        )
        served = await llm.learn_room()
        asked = [
            {"role": "system", "content": "word " * 2_000},
            {"role": "user", "content": "Hi"},
        ]
        said = [piece async for piece in llm.chat(asked)]
        await llm.close()
    assert served.room == llm.told_window == 8_192
    assert "".join(said) == "Hello." and not server.refused
