"""Unit tests for ``llm/openai/outcome.py`` through a real provider and SDK."""

import httpx
import pytest

from kohakuterrarium.errors import UnusableResponseError
from kohakuterrarium.llm.grok.auth import GROK_CLI_BASE_URL, GrokToken
from kohakuterrarium.llm.grok.provider import GrokSubscriptionProvider
from kohakuterrarium.llm.openai.outcome import ReportedStreamError
from tests.helpers.models.chat_answers import (
    TOOL_CALL,
    USAGE,
    answer,
    attach_transport,
    chat_provider,
)

pytestmark = pytest.mark.real_llm_provider

HISTORY = [{"role": "user", "content": "q"}]
FILTERED = {"finish_reason": "content_filter"}
CALL = {"tool_calls": [TOOL_CALL]}


async def drive(provider, streaming):
    """Send one request; return the text that arrived and the error, if any."""
    text = ""
    try:
        if streaming:
            async for chunk in provider.chat(HISTORY):
                text += chunk
        else:
            text = (await provider.chat_complete(HISTORY)).content
    except (UnusableResponseError, ReportedStreamError) as exc:
        return text, exc
    return text, None


async def ask(streaming, *replies, **kwargs):
    wire = []
    provider = await chat_provider(list(replies), wire, **kwargs)
    text, error = await drive(provider, streaming)
    await provider.close()
    return provider, text, error, wire


@pytest.mark.parametrize("streaming", [True, False])
class TestDeclined:
    @pytest.mark.parametrize(
        "content", [{}, {"content": "partial"}, CALL, {"content": "partial", **CALL}]
    )
    async def test_a_filtered_answer_is_raised_once_and_runs_no_tool(
        self, streaming, content
    ):
        provider, text, error, wire = await ask(streaming, {**content, **FILTERED})
        assert isinstance(error, UnusableResponseError)
        assert error.reason == "content_filter" and error.keep_text
        assert "declined this request to test-model (content_filter)." in str(error)
        assert "switch to another model" in str(error)
        assert text == (content.get("content", "") if streaming else "")
        assert provider.last_tool_calls == []
        assert provider.last_assistant_extra_fields == {}
        assert (
            provider.lost_usage[-1]["completion_tokens"] == USAGE["completion_tokens"]
        )
        assert len(wire) == 1

    @pytest.mark.parametrize("content", [{}, CALL])
    async def test_gemini_names_the_filter_behind_the_ending(self, streaming, content):
        ending = {"finish_reason": "content_filter: SAFETY"}
        provider, _, error, wire = await ask(streaming, {**content, **ending})
        assert isinstance(error, UnusableResponseError) and error.declined
        assert error.reason == "content_filter"
        assert "(content_filter, SAFETY)." in str(error)
        assert provider.last_tool_calls == [] and len(wire) == 1

    async def test_openrouter_refusal_shows_the_native_reason_and_the_explanation(
        self, streaming
    ):
        *_, error, _ = await ask(
            streaming,
            {
                **CALL,
                **FILTERED,
                "native_finish_reason": "refusal",
                "refusal": "It could enable cyber harm.",
            },
        )
        assert error.reason == "content_filter"
        assert "(content_filter, refusal). It could enable cyber harm." in str(error)

    async def test_a_refusal_message_declines_with_a_normal_finish_reason(
        self, streaming
    ):
        provider, _, error, _ = await ask(
            streaming, {"refusal": "I can't help.", **CALL, "finish_reason": "stop"}
        )
        assert error.reason == "refusal"
        assert "(refusal). I can't help." in str(error)
        assert provider.last_tool_calls == []

    @pytest.mark.parametrize("kind", ["content_policy_violation", "refusal"])
    async def test_a_policy_error_inside_the_answer_is_not_retried(
        self, streaming, kind
    ):
        reported = {
            "code": 403,
            "message": "Flagged.",
            "metadata": {"error_type": kind},
        }
        provider, text, error, wire = await ask(
            streaming, {"content": "seen", **CALL, "error": reported}
        )
        assert isinstance(error, UnusableResponseError) and error.reason == kind
        assert "Flagged." in str(error)
        assert text == ("seen" if streaming else "")
        assert provider.last_tool_calls == [] and len(wire) == 1

    async def test_a_prompt_filter_rejection_is_the_same_error(self, streaming):
        sent = []

        def respond(request):
            sent.append(request)
            error = {"code": "content_filter", "message": "Filtered.", "status": 400}
            return httpx.Response(400, json={"error": error})

        provider = await chat_provider([{}], [])
        await attach_transport(provider, respond)
        _, error = await drive(provider, streaming)
        assert isinstance(error, UnusableResponseError)
        assert "(content_filter). Filtered." in str(error)
        assert len(sent) == 1

    async def test_the_grok_login_provider_declines_the_same_way(
        self, streaming, monkeypatch
    ):
        token = GrokToken(
            access_token="t", source="grok-cli", base_url=GROK_CLI_BASE_URL
        )

        async def candidates(_rejected):
            yield token

        login = "kohakuterrarium.llm.grok.provider.GrokTokens."
        monkeypatch.setattr(login + "load_candidates", lambda: [token])
        monkeypatch.setattr(login + "request_candidates", candidates)
        provider = GrokSubscriptionProvider(model="grok-test")
        monkeypatch.setattr(provider, "_activate", lambda _token: None)
        reply = {"refusal": "Unable.", **CALL, "finish_reason": "stop"}
        await attach_transport(provider, lambda _request: answer(streaming, **reply))
        _, error = await drive(provider, streaming)
        assert isinstance(error, UnusableResponseError)
        assert provider.last_tool_calls == []


@pytest.mark.parametrize("streaming", [True, False])
class TestOutputLimit:
    @pytest.mark.parametrize("content", [{}, {"content": "  \n"}])
    async def test_an_empty_truncated_answer_names_the_limit(self, streaming, content):
        *_, error, wire = await ask(
            streaming, {**content, "finish_reason": "length"}, max_tokens=64
        )
        assert "output limit of 64 tokens" in str(error)
        assert (error.reason, error.keep_text) == ("length", False)
        assert len(wire) == 1

    async def test_the_limit_is_left_out_when_the_request_sets_none(self, streaming):
        *_, error, _ = await ask(streaming, {"finish_reason": "length"})
        assert "its whole output limit before" in str(error)

    async def test_a_truncated_answer_with_text_is_used(self, streaming):
        for reason, cut in (("length", True), ("stop", False)):
            provider, text, error, _ = await ask(
                streaming, {"content": "half", "finish_reason": reason}
            )
            assert (text, error) == ("half", None)
            assert provider.answer_was_cut is cut

    async def test_a_filled_context_window_allows_context_recovery(self, streaming):
        *_, error, _ = await ask(
            streaming,
            {
                "finish_reason": "length",
                "native_finish_reason": "model_context_window_exceeded",
            },
        )
        assert error.context_overflow and "context window" in str(error)


@pytest.mark.parametrize("streaming", [True, False])
class TestUndocumentedValues:
    @pytest.mark.parametrize(
        "ending",
        [
            {"finish_reason": "eos_token"},
            {"finish_reason": "refusal"},
            {"finish_reason": "CONTENT_FILTER"},
            {"finish_reason": ""},
            {"finish_reason": None},
            {},
            {"finish_reason": "stop", "native_finish_reason": "refusal"},
            {"finish_reason": "stop", "refusal": None},
            {"finish_reason": "stop", "refusal": ""},
            {"finish_reason": "stop", "refusal": False},
        ],
    )
    async def test_text_and_tool_calls_are_used(self, streaming, ending):
        provider, text, error, wire = await ask(
            streaming, {"content": "ok", **CALL, **ending}
        )
        assert (text, error) == ("ok", None)
        assert [call.name for call in provider.last_tool_calls] == ["scratchpad"]
        assert len(wire) == 1

    async def test_an_empty_answer_without_a_reason_stays_empty(self, streaming):
        _, text, error, _ = await ask(streaming, {"content": ""})
        assert (text, error) == ("", None)


@pytest.mark.parametrize("streaming", [True, False])
class TestReportedErrors:
    async def test_a_provider_failure_inside_the_answer_is_retried(self, streaming):
        failure = {
            "code": 502,
            "message": "Provider disconnected",
            "metadata": {"error_type": "provider_unavailable"},
        }
        provider, text, error, wire = await ask(
            streaming,
            {**CALL, "error": failure},
            {"content": "ok", "finish_reason": "stop"},
        )
        assert (text, error) == ("ok", None)
        assert provider.last_tool_calls == [] and len(wire) == 2

    async def test_an_error_ending_without_details_is_no_answer(self, streaming):
        provider, _, error, wire = await ask(
            streaming, {**CALL, "finish_reason": "error"}
        )
        assert isinstance(error, ReportedStreamError)
        assert provider.last_tool_calls == [] and len(wire) == 3

    async def test_an_error_on_the_choice_keeps_its_status(self, streaming):
        failure = {"code": 400, "message": "Bad tool."}
        reply = {**CALL, "finish_reason": "error", "choice_error": failure}
        *_, error, wire = await ask(streaming, reply)
        assert (str(error), error.status_code) == ("Bad tool.", 400)
        assert len(wire) == 1
