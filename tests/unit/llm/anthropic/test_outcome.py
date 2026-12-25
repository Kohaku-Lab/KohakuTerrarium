"""Unit tests for ``llm/anthropic/outcome.py`` through a real provider and SDK."""

import pytest

from kohakuterrarium.errors import UnusableResponseError
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from tests.helpers.models.anthropic_stream import anthropic_provider

pytestmark = pytest.mark.real_llm_provider

MODEL = "claude-opus-5-6"
HISTORY = [{"role": "user", "content": "q"}]
TEXT = {"type": "text", "text": "partial"}
THOUGHT = {"type": "thinking", "thinking": "", "signature": "s"}
CALL = {"type": "tool_use", "id": "t1", "name": "bash", "input": {"command": "ls"}}
REFUSAL = {
    "stop_reason": "refusal",
    "stop_details": {
        "type": "refusal",
        "category": "cyber",
        "explanation": "It could enable cyber harm.",
    },
}


async def answer(outcome, streaming, **kwargs):
    """Send one request; return the provider, its text, the error and the requests."""
    wire = []
    provider = anthropic_provider(
        MODEL,
        wire,
        outcome=outcome,
        retry_policy=RetryPolicy(max_retries=2, base_delay=0, jitter=0),
        **kwargs,
    )
    text, error = "", None
    try:
        if streaming:
            async for chunk in provider.chat(HISTORY):
                text += chunk
        else:
            text = (await provider.chat_complete(HISTORY)).content
    except UnusableResponseError as exc:
        error = exc
    return provider, text, error, wire


@pytest.mark.parametrize("streaming", [True, False])
class TestUnusableResponses:
    @pytest.mark.parametrize("content", [[], [TEXT, CALL]])
    async def test_a_declined_request_is_raised_once_and_runs_no_tool(
        self, streaming, content
    ):
        provider, _, error, wire = await answer(
            {**REFUSAL, "content": content}, streaming
        )
        assert (error.reason, error.category) == ("refusal", "cyber")
        assert "(cyber). It could enable cyber harm." in str(error)
        assert "switch to another model" in str(error)
        assert provider.last_tool_calls == []
        assert provider.last_assistant_extra_fields == {}
        assert provider.lost_usage[-1]["output_tokens"] == 5
        assert len(wire) == 1

    @pytest.mark.parametrize(
        "details", [None, {"type": "refusal", "category": None, "explanation": None}]
    )
    async def test_a_refusal_without_details_still_says_what_happened(
        self, streaming, details
    ):
        outcome = {"stop_reason": "refusal", "stop_details": details, "content": []}
        _, _, error, _ = await answer(outcome, streaming)
        assert error.category == ""
        assert f"The safeguards of {MODEL} declined this request. " in str(error)
        assert "None" not in str(error)

    async def test_a_schema_failure_discards_its_tool_calls(self, streaming):
        outcome = {"stop_reason": "schema_enforcement_failed", "content": [CALL]}
        provider, _, error, wire = await answer(outcome, streaming)
        assert error.reason == "schema_enforcement_failed"
        assert provider.last_tool_calls == [] and len(wire) == 1

    async def test_an_output_limit_spent_on_thinking_is_raised(self, streaming):
        outcome = {"stop_reason": "max_tokens", "content": [THOUGHT]}
        _, _, error, wire = await answer(outcome, streaming, max_tokens=777)
        assert error.reason == "max_tokens" and "777 tokens" in str(error)
        assert len(wire) == 1

    async def test_a_window_filled_by_thinking_asks_for_a_smaller_context(
        self, streaming
    ):
        wire = []
        provider = anthropic_provider(
            MODEL,
            wire,
            outcome={"stop_reason": "model_context_window_exceeded", "content": []},
        )
        asked = []

        async def rescue():
            asked.append(True)
            return HISTORY[:1]

        provider._overflow_rescue = rescue
        history = [*HISTORY, {"role": "assistant", "content": "a"}, *HISTORY]
        with pytest.raises(UnusableResponseError, match="context window"):
            if streaming:
                [chunk async for chunk in provider.chat(history)]
            else:
                await provider.chat_complete(history)
        assert asked == [True]
        assert [len(body["messages"]) for body in wire] == [3, 1]

    async def test_a_truncated_answer_with_text_is_kept(self, streaming):
        outcome = {"stop_reason": "max_tokens", "content": [THOUGHT, TEXT]}
        provider, text, error, _ = await answer(outcome, streaming)
        assert error is None and text == "partial" and provider.answer_was_cut

    async def test_a_finished_tool_call_is_returned(self, streaming):
        outcome = {"stop_reason": "tool_use", "content": [CALL]}
        provider, _, error, _ = await answer(outcome, streaming)
        assert error is None
        assert [c.parsed_arguments() for c in provider.last_tool_calls] == [
            {"command": "ls"}
        ]

    async def test_an_empty_finished_answer_is_not_an_error(self, streaming):
        outcome = {"stop_reason": "end_turn", "content": []}
        _, text, error, _ = await answer(outcome, streaming)
        assert error is None and text == ""
