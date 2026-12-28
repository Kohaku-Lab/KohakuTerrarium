"""Unit tests for ``llm/responses/outcome.py`` through the providers that use it.

The HTTP path runs the Codex provider on the real SDK; the WebSocket path runs
both providers on a scripted connection.
"""

import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.errors import (
    CutCallError,
    ResponseStreamError,
    UnusableResponseError,
)
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from kohakuterrarium.llm.responses.ws_recovery import ResponsesWSError
from tests.helpers.models.chat_answers import attach_transport, sse

pytestmark = pytest.mark.real_llm_provider

TEXT = {"type": "response.output_text.delta", "delta": "partial"}
CALL_ITEM = {
    "type": "function_call",
    "call_id": "c1",
    "name": "bash",
    "arguments": "{}",
}
EMPTY = {"arguments": ""}
CALL = {"type": "response.output_item.done", "item": CALL_ITEM}
REFUSAL_DELTA = {"type": "response.refusal.delta", "delta": "I can't help."}
REFUSAL_ITEM = {
    "type": "message",
    "role": "assistant",
    "content": [{"type": "refusal", "refusal": "I can't help."}],
}
REFUSAL_DONE = {"type": "response.output_item.done", "item": REFUSAL_ITEM}


def ending(status, **response):
    body = {"id": "r1", "status": status, "output": [], **response}
    return {"type": f"response.{status}", "response": body}


def incomplete(reason, **response):
    return ending("incomplete", incomplete_details={"reason": reason}, **response)


def failed(code, **response):
    return ending("failed", error={"code": code, "message": "Flagged."}, **response)


def objects(value):
    return json.loads(json.dumps(value), object_hook=lambda d: SimpleNamespace(**d))


class Socket:
    """A Responses WebSocket connection that plays the same events every time."""

    def __init__(self, events, sent):
        self.events, self.sent = events, sent

    async def enter(self):
        return self

    async def send(self, event):
        self.sent.append(event)

    async def __aiter__(self):
        for event in self.events:
            yield objects(event)

    async def close(self):
        pass


async def ask(path, *events, **kwargs):
    """Play the events once; return the provider, its text, the error and requests."""
    sent = []
    kind = OpenAIProvider if path == "openai-ws" else CodexOAuthProvider
    provider = kind(
        model="test-model",
        api_key="k",
        base_url="https://h.test/v1",
        websocket_mode=path != "codex-http",
        retry_policy=RetryPolicy(max_retries=2, base_delay=0, jitter=0),
        **kwargs,
    )
    if path == "codex-http":

        def respond(request):
            sent.append(request)
            return sse(*events)

        await provider.ensure_authenticated()
        await attach_transport(provider, respond)
    else:
        connect = lambda **_: Socket(events, sent)
        provider._client = SimpleNamespace(responses=SimpleNamespace(connect=connect))
    text, error = "", None
    try:
        async for chunk in provider.chat([{"role": "user", "content": "q"}]):
            text += chunk
    except (UnusableResponseError, ResponseStreamError, ResponsesWSError) as exc:
        error = exc
    return provider, text, error, sent


@pytest.mark.parametrize("path", ["codex-http", "codex-ws", "openai-ws"])
class TestResponsesOutcome:
    @pytest.mark.parametrize(
        ("events", "reason", "explanation"),
        [
            ([incomplete("content_filter")], "content_filter", ""),
            ([REFUSAL_DELTA, incomplete("content_filter")], "content_filter", "I can"),
            (
                [incomplete("content_filter", output=[REFUSAL_ITEM])],
                "content_filter",
                "I can't help.",
            ),
            ([REFUSAL_DELTA, ending("completed")], "refusal", "I can't help."),
            ([REFUSAL_DELTA, REFUSAL_DONE, ending("completed")], "refusal", "help. T"),
            ([failed("cyber_policy")], "cyber_policy", "Flagged."),
            ([failed("bio_policy")], "bio_policy", "Flagged."),
            (
                [failed("invalid_prompt", error_type="refusal")],
                "refusal",
                "Flagged.",
            ),
            (
                [{"type": "error", "code": "cyber_policy", "message": "Flagged."}],
                "cyber_policy",
                "Flagged.",
            ),
        ],
    )
    @pytest.mark.parametrize("before", [[], [CALL], [TEXT, CALL]])
    async def test_a_declined_answer_is_raised_once_and_runs_no_tool(
        self, path, before, events, reason, explanation
    ):
        provider, text, error, sent = await ask(path, *before, *events)
        assert isinstance(error, UnusableResponseError)
        assert error.reason == reason and error.keep_text
        assert f"declined this request to test-model ({reason})." in str(error)
        assert explanation in str(error)
        assert str(error).count("I can't help.") <= 1
        assert text == ("partial" if TEXT in before else "")
        assert provider.last_tool_calls == []
        assert provider.last_assistant_extra_fields == {}
        assert len(sent) == 1

    async def test_an_empty_truncated_answer_names_the_output_limit(self, path):
        *_, error, sent = await ask(path, incomplete("max_output_tokens"))
        assert isinstance(error, UnusableResponseError)
        assert (error.reason, error.keep_text) == ("max_output_tokens", False)
        assert "test-model used its whole output limit" in str(error)
        assert len(sent) == 1

    @pytest.mark.parametrize("before", [[], [TEXT], [CALL]])
    @pytest.mark.parametrize("told_at_end", [True, False])
    async def test_a_call_cut_at_the_limit_is_described_and_not_run(
        self, path, before, told_at_end
    ):
        written = "a" * 600 + "b" * 600
        item = {**CALL_ITEM, "id": "i2", "name": "write", "status": "incomplete"}
        place = {"output_index": 1, "item_id": "i2"}
        events = [
            {**place, "type": "response.output_item.added", "item": item | EMPTY},
            *(
                {**place, "type": "response.function_call_arguments.delta", "delta": d}
                for d in ("a" * 600, "b" * 600)
            ),
        ]
        if told_at_end:
            whole = {**item, "arguments": written}
            events.append({**place, "type": "response.output_item.done", "item": whole})
        *_, error, sent = asked = await ask(
            path, *before, *events, incomplete("max_output_tokens")
        )
        assert isinstance(error, CutCallError) and error.keep_text
        assert (error.tool, error.size) == ("write", 1200)
        assert (error.start, error.end) == ("a" * 500, "b" * 500)
        assert error.response_outcome["reason"] == "max_output_tokens"
        assert error.response_outcome["cut_call"]["tool"] == "write"
        assert asked[0].last_tool_calls == [] and len(sent) == 1

    @pytest.mark.parametrize(
        "events",
        [
            [TEXT, incomplete("max_output_tokens")],
            [CALL, incomplete("max_output_tokens")],
            [TEXT, incomplete("steered")],
            [incomplete("something_new")],
            [ending("incomplete", incomplete_details=None)],
            [failed("server_error")],
            [failed("invalid_prompt")],
            [failed("something_new", error_type="something_new")],
        ],
    )
    async def test_other_endings_keep_their_own_error(self, path, events):
        provider, _, error, sent = await ask(path, *events)
        expected = ResponseStreamError if path == "codex-http" else ResponsesWSError
        assert isinstance(error, expected)
        assert provider.last_tool_calls == []
        assert len(sent) == 1

    @pytest.mark.parametrize(
        "response",
        [
            {},
            {"incomplete_details": {"reason": "content_filter"}},
            {"error": None, "error_type": "refusal"},
        ],
    )
    async def test_a_completed_answer_is_used(self, path, response):
        empty = {"type": "response.refusal.delta", "delta": ""}
        provider, text, error, _ = await ask(
            path, TEXT, CALL, empty, ending("completed", **response)
        )
        assert (text, error) == ("partial", None)
        assert [call.name for call in provider.last_tool_calls] == ["bash"]


async def test_the_openai_limit_is_named_when_the_request_sets_one():
    *_, error, _ = await ask(
        "openai-ws", incomplete("max_output_tokens"), max_tokens=64
    )
    assert "output limit of 64 tokens" in str(error)


async def test_a_policy_error_the_sdk_raises_is_not_retried():
    """An event with a nested ``error`` leaves the SDK stream as an ``APIError``."""
    nested = {
        "type": "error",
        "error": {"code": "cyber_policy", "message": "Flagged."},
    }
    provider, text, error, sent = await ask("codex-http", TEXT, CALL, nested)
    assert isinstance(error, UnusableResponseError)
    assert (error.reason, text, len(sent)) == ("cyber_policy", "partial", 1)
    assert provider.last_tool_calls == []


async def test_a_dropped_stream_after_refusal_text_is_not_a_decision():
    *_, error, _ = await ask("codex-http", REFUSAL_DELTA)
    assert isinstance(error, ResponseStreamError)
