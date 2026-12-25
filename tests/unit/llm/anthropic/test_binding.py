"""Unit tests for ``llm/anthropic/binding.py`` through a real provider and SDK.

The mocked transport refuses replayed thinking blocks the way the Messages API
does when their ``tools`` or earlier messages have changed.
"""

import pytest

from kohakuterrarium.llm.anthropic.format import KT_CONTENT_KEY
from tests.helpers.models.anthropic_stream import ANSWER, anthropic_provider

pytestmark = pytest.mark.real_llm_provider

MODEL = "claude-fable-5-2"
BETA = "thinking-binding-controls-2026-08-01"
REFUSAL = (
    "messages.1.content.0: Invalid `signature` in `thinking` block. "
    "The block is bound to a different conversation."
)
ADAPTIVE = {"type": "adaptive", "display": "summarized"}
HISTORY = [
    {"role": "user", "content": "q"},
    {
        "role": "assistant",
        "content": "a",
        KT_CONTENT_KEY: [
            {"type": "thinking", "thinking": "t", "signature": "stale"},
            {"type": "text", "text": "a"},
        ],
    },
    {"role": "user", "content": "next"},
    {
        "role": "assistant",
        "content": "",
        KT_CONTENT_KEY: [{"type": "redacted_thinking", "data": "opaque"}],
    },
    {"role": "user", "content": "again"},
]


def thinking_types(body):
    return [
        block["type"]
        for message in body["messages"]
        if isinstance(message["content"], list)
        for block in message["content"]
        if block["type"] in {"thinking", "redacted_thinking"}
    ]


def refusing_provider(
    wire, message=REFUSAL, always=False, model=MODEL, **provider_kwargs
):
    """A provider whose API rejects replayed thinking unless told to drop it."""

    def refuse(request, body):
        beta = request.headers.get("anthropic-beta", "")
        wire.append((body, beta))
        binding = body.get("thinking", {}).get("block_binding")
        accepted = binding == {"prefix_mismatch_behavior": "drop_block"} and (
            BETA in beta.split(",")
        )
        return message if always or (thinking_types(body) and not accepted) else None

    return anthropic_provider(model, refuse=refuse, **provider_kwargs)


async def send(provider, streaming):
    if streaming:
        return "".join([chunk async for chunk in provider.chat(HISTORY)])
    return (await provider.chat_complete(HISTORY)).content


class TestRefusedThinkingBinding:
    @pytest.mark.parametrize("streaming", [True, False])
    async def test_refused_request_is_resent_with_drop_block(self, streaming):
        wire = []
        provider = refusing_provider(wire, extra_body={"thinking": ADAPTIVE})
        assert await send(provider, streaming) == ANSWER
        (first, first_beta), (second, second_beta) = wire
        assert first["thinking"] == ADAPTIVE and first_beta == ""
        assert second["thinking"] == {
            **ADAPTIVE,
            "block_binding": {"prefix_mismatch_behavior": "drop_block"},
        }
        assert second_beta == BETA
        assert second["messages"] == first["messages"]

        # The stale blocks stay in history, so later requests opt in up front.
        assert await send(provider, streaming) == ANSWER
        assert len(wire) == 3 and wire[2][1] == BETA

    async def test_unset_thinking_is_sent_as_adaptive(self):
        wire = []
        assert await send(refusing_provider(wire), True) == ANSWER
        assert wire[1][0]["thinking"]["type"] == "adaptive"

    async def test_configured_beta_headers_are_kept(self):
        wire = []
        provider = refusing_provider(
            wire, extra_headers={"Anthropic-Beta": "context-1m-2025-08-07"}
        )
        assert await send(provider, False) == ANSWER
        assert wire[1][1] == f"context-1m-2025-08-07,{BETA}"

    async def test_per_request_headers_are_kept(self):
        wire = []
        provider = refusing_provider(
            wire,
            extra_body={"extra_headers": {"anthropic-beta": "a-beta", "x-trace": "1"}},
        )
        assert await send(provider, False) == ANSWER
        assert wire[1][1] == f"a-beta,{BETA}"

    @pytest.mark.parametrize(
        ("model", "mode"),
        [("claude-haiku-5-5", "disabled"), ("claude-sonnet-5-5", "between_tools")],
    )
    async def test_thinking_off_removes_the_replayed_blocks(self, model, mode):
        wire = []
        provider = refusing_provider(
            wire, model=model, extra_body={"thinking": {"type": mode}}
        )
        assert await send(provider, True) == ANSWER
        body, beta = wire[1]
        assert body["thinking"] == {"type": mode} and beta == ""
        assert thinking_types(body) == []
        # The turn that held only thinking is left out rather than sent empty.
        assert [m["role"] for m in body["messages"]] == [
            "user",
            "assistant",
            "user",
            "user",
        ]
        assert HISTORY[1][KT_CONTENT_KEY][0]["type"] == "thinking"

    async def test_sibling_model_starts_without_the_setting(self):
        wire = []
        provider = refusing_provider(wire)
        await send(provider, False)
        await send(provider.with_model("claude-opus-4-8"), False)
        assert "thinking" not in wire[2][0] and wire[2][1] == ""

    @pytest.mark.parametrize("streaming", [True, False])
    async def test_a_second_refusal_is_raised(self, streaming):
        wire = []
        with pytest.raises(Exception, match="bound to a different conversation"):
            await send(refusing_provider(wire, always=True), streaming)
        assert len(wire) == 2

    async def test_an_explicit_binding_choice_is_not_overridden(self):
        wire = []
        thinking = {**ADAPTIVE, "block_binding": {"prefix_mismatch_behavior": "error"}}
        provider = refusing_provider(wire, extra_body={"thinking": thinking})
        with pytest.raises(Exception, match="bound to a different conversation"):
            await send(provider, False)
        assert [body["thinking"] for body, _ in wire] == [thinking, thinking]

    async def test_other_bad_requests_are_not_resent(self):
        wire = []
        provider = refusing_provider(
            wire, message="Invalid `signature` in `thinking` block", always=True
        )
        with pytest.raises(Exception, match="Invalid `signature`"):
            await send(provider, False)
        assert len(wire) == 1 and wire[0][1] == ""
