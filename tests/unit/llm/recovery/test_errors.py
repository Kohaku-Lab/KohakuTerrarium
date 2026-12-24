"""Unit tests for ``llm/recovery/errors.py`` — provider-boundary recovery.

Behavior-first: assert the exact ErrorClass an exception classifies to,
the RetryPolicy.from_value coercion rules, the capped-exponential
backoff math, and the emergency context-drop reducer's splice result
(which messages survive, the synthetic placeholder content).
"""

import asyncio
from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.errors import MediaReferenceError
from kohakuterrarium.llm.recovery import errors as recovery

from kohakuterrarium.llm.recovery.errors import (
    ErrorClass,
    RetryPolicy,
    backoff_delay,
    classify_openai_error,
    drop_last_tool_round,
    format_drop_placeholder,
    provider_error_text,
)


class _HTTPError(Exception):
    def __init__(self, message="", status_code=None, body=None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class TestClassifyOpenAIError:
    @pytest.mark.parametrize(
        "path",
        [
            "missing.png",
            "invalid_image.png",
            "timeout.png",
            "context_length_exceeded.png",
        ],
    )
    def test_required_local_media_errors_are_terminal_regardless_of_filename(
        self, path
    ):
        error_class = classify_openai_error(
            MediaReferenceError(f"Required local media is unavailable: {path}")
        )
        assert error_class == ErrorClass.USER_ERROR
        assert error_class not in RetryPolicy().retry_classes

    @pytest.mark.parametrize(
        "exc",
        [
            TypeError("create() got an unexpected keyword argument 'temperature'"),
            AttributeError("'NoneType' object has no attribute 'content'"),
            NameError("name 'x' is not defined"),
            NotImplementedError(),
        ],
    )
    def test_programming_errors_are_not_retried(self, exc):
        assert classify_openai_error(exc) == ErrorClass.UNKNOWN
        assert ErrorClass.UNKNOWN not in RetryPolicy().retry_classes

    def test_timeout_is_transient(self):
        assert classify_openai_error(asyncio.TimeoutError()) == ErrorClass.TRANSIENT
        assert classify_openai_error(TimeoutError()) == ErrorClass.TRANSIENT

    def test_bare_413_status_is_oversize(self):
        assert classify_openai_error(_HTTPError(status_code=413)) == ErrorClass.OVERSIZE

    @pytest.mark.parametrize(
        "message, status, body",
        [
            ("<html><title>413 Request Entity Too Large</title></html>", 413, None),
            ("received 1009 (message too big); then sent 1009", None, None),
            ("Payload Too Large", 400, None),
            ("413 Content Too Large", None, None),
            (
                "Error code: 413",
                413,
                {
                    "type": "error",
                    "error": {
                        "type": "request_too_large",
                        "message": "Request exceeds the maximum allowed number of bytes.",
                    },
                },
            ),
        ],
    )
    def test_byte_size_refusals_are_oversize(self, message, status, body):
        exc = _HTTPError(message, status_code=status, body=body)
        assert classify_openai_error(exc) == ErrorClass.OVERSIZE
        assert ErrorClass.OVERSIZE not in RetryPolicy().retry_classes

    @pytest.mark.parametrize(
        "error_type, expected",
        [
            ("payload_too_large", ErrorClass.OVERSIZE),
            ("context_length_exceeded", ErrorClass.OVERFLOW),
            ("token_limit_exceeded", ErrorClass.OVERFLOW),
            ("string_too_long", ErrorClass.CONTENT),
            ("invalid_image", ErrorClass.CONTENT),
            ("image_too_large", ErrorClass.CONTENT),
            ("image_too_small", ErrorClass.CONTENT),
            ("unsupported_image_format", ErrorClass.CONTENT),
            ("image_download_failed", ErrorClass.CONTENT),
            ("rate_limit_exceeded", ErrorClass.RATE_LIMIT),
        ],
    )
    def test_openrouter_metadata_error_type_decides(self, error_type, expected):
        # OpenRouter's message is generic; the category lives in metadata.error_type.
        body = {
            "error": {
                "code": 400,
                "message": "Provider returned error",
                "metadata": {"error_type": error_type},
            }
        }
        exc = _HTTPError("Error code: 400", status_code=400, body=body)
        assert classify_openai_error(exc) == expected

    @pytest.mark.parametrize(
        "message, expected",
        [
            ("Request payload too large", ErrorClass.OVERSIZE),
            ("Entity too large", ErrorClass.OVERSIZE),
            (
                "You uploaded an unsupported image. Please make sure your image is "
                "below 20 MB in size",
                ErrorClass.CONTENT,
            ),
            (
                "At least one of the image dimensions exceed max allowed size for "
                "many-image requests: 2000 pixels",
                ErrorClass.CONTENT,
            ),
            (
                "The input token count (1200000) exceeds the maximum number of "
                "tokens allowed (1048576).",
                ErrorClass.OVERFLOW,
            ),
        ],
    )
    def test_documented_provider_wordings(self, message, expected):
        assert classify_openai_error(_HTTPError(message, status_code=400)) == expected

    def test_oversize_flag_on_transport_error_is_oversize(self):
        exc = _HTTPError("frame refused")
        exc.oversize = True
        assert classify_openai_error(exc) == ErrorClass.OVERSIZE

    def test_413_with_token_wording_stays_overflow(self):
        exc = _HTTPError("context_length_exceeded: too many tokens", status_code=413)
        assert classify_openai_error(exc) == ErrorClass.OVERFLOW

    def test_context_length_marker_is_overflow(self):
        exc = _HTTPError("this model's maximum context length is 8192", status_code=400)
        assert classify_openai_error(exc) == ErrorClass.OVERFLOW

    @pytest.mark.parametrize(
        "message",
        [
            "prompt is too long: 1039019 tokens > 1000000 maximum",
            "input length and `max_tokens` exceed context limit: "
            "990000 + 32000 > 1000000, decrease input length or `max_tokens`",
        ],
    )
    def test_anthropic_context_overflow_messages_are_overflow(self, message):
        body = {
            "type": "error",
            "error": {"type": "invalid_request_error", "message": message},
        }
        exc = _HTTPError(f"Error code: 400 - {body}", status_code=400, body=body)
        assert classify_openai_error(exc) == ErrorClass.OVERFLOW

    def test_429_status_is_rate_limit(self):
        assert (
            classify_openai_error(_HTTPError(status_code=429)) == ErrorClass.RATE_LIMIT
        )

    def test_rate_limit_marker_is_rate_limit(self):
        exc = _HTTPError("too many requests, slow down")
        assert classify_openai_error(exc) == ErrorClass.RATE_LIMIT

    def test_5xx_status_is_server(self):
        assert classify_openai_error(_HTTPError(status_code=503)) == ErrorClass.SERVER

    def test_local_media_500_is_user_error_not_retried(self):
        exc = _HTTPError(
            "Cannot load local files without --allowed-local-media-path",
            status_code=500,
        )
        assert classify_openai_error(exc) == ErrorClass.USER_ERROR
        assert ErrorClass.USER_ERROR not in RetryPolicy().retry_classes

    def test_cannot_load_local_files_500_is_user_error(self):
        exc = _HTTPError("cannot load local files from file://", status_code=500)
        assert classify_openai_error(exc) == ErrorClass.USER_ERROR

    def test_4xx_user_status_is_user_error(self):
        assert (
            classify_openai_error(_HTTPError(status_code=401)) == ErrorClass.USER_ERROR
        )
        assert (
            classify_openai_error(_HTTPError(status_code=404)) == ErrorClass.USER_ERROR
        )

    def test_transient_marker_is_transient(self):
        # a markered network error with NO status code lands TRANSIENT
        # (a 400 would instead be classified USER_ERROR by status alone)
        assert (
            classify_openai_error(_HTTPError("connection reset by peer"))
            == ErrorClass.TRANSIENT
        )

    def test_no_status_unknown_error_treated_as_transient(self):
        # request died before the server answered → transient long-tail
        assert classify_openai_error(_HTTPError("weird dns failure")) == (
            ErrorClass.TRANSIENT
        )

    def test_unhandled_status_code_is_unknown(self):
        # server DID respond, but with a status we have no rule for
        assert classify_openai_error(_HTTPError(status_code=302)) == ErrorClass.UNKNOWN

    def test_error_payload_code_field_classifies(self):
        exc = _HTTPError(body={"error": {"code": "context_length_exceeded"}})
        assert classify_openai_error(exc) == ErrorClass.OVERFLOW

    @pytest.mark.parametrize(
        "message, body",
        [
            ("Invalid image data", None),
            ("Error code: 400", {"error": {"code": "invalid_image_format"}}),
            ("messages.3.content.1.image.source.base64: image exceeds 5 MB", None),
            ("Could not process image", None),
            ("Exceeded maximum number of images (50) allowed in the request", None),
            (
                "Invalid 'input[12].output': string too long. Expected a string "
                "with maximum length 10485760",
                None,
            ),
        ],
    )
    def test_refused_request_content_is_content(self, message, body):
        exc = _HTTPError(message, status_code=400, body=body)
        assert classify_openai_error(exc) == ErrorClass.CONTENT
        assert ErrorClass.CONTENT not in RetryPolicy().retry_classes

    def test_token_overflow_wins_over_content_wording(self):
        exc = _HTTPError("request too large: image exceeds context", status_code=413)
        assert classify_openai_error(exc) == ErrorClass.OVERFLOW

    def test_plain_bad_request_stays_user_error(self):
        exc = _HTTPError("Unrecognized request argument: temperature", status_code=400)
        assert classify_openai_error(exc) == ErrorClass.USER_ERROR

    def test_class_name_marker_classifies_when_message_sparse(self):
        # a bare RemoteProtocolError-style exception with empty message
        class RemoteProtocolError(Exception):
            pass

        assert classify_openai_error(RemoteProtocolError()) == ErrorClass.TRANSIENT

    def test_oversize_marker_in_a_non_json_body_decides(self):
        # openai 3.38 stopped folding a string body into str(exc).
        exc = _HTTPError(
            "Error code: 400",
            status_code=400,
            body="<html><title>413 Request Entity Too Large</title></html>",
        )
        assert classify_openai_error(exc) == ErrorClass.OVERSIZE


class TestProviderErrorText:
    def test_non_json_body_reaches_the_diagnostic_text(self):
        body = "<html><head><title>413 Request Entity Too Large</title></head></html>"
        exc = _HTTPError("Error code: 413", status_code=413, body=body)
        assert body in provider_error_text(exc)

    def test_json_body_contributes_fields_not_its_repr(self):
        body = {"error": {"message": "string too long", "type": "invalid_request"}}
        text = provider_error_text(_HTTPError("Error code: 400", 400, body))
        assert "string too long" in text and "invalid_request" in text
        assert "{'error'" not in text

    def test_bytes_body_is_decoded(self):
        exc = _HTTPError("Error code: 413", 413, b"413 Request Entity Too Large")
        assert "413 Request Entity Too Large" in provider_error_text(exc)

    def test_message_carries_an_exception_without_a_body_or_payload(self):
        # The note goes to the model, so no SDK class name leaks into it.
        exc = _HTTPError("connection reset", 500)
        assert provider_error_text(exc) == "connection reset"

    def test_a_huge_body_is_bounded(self):
        exc = _HTTPError("Error code: 413", 413, "x" * 10_000)
        assert len(provider_error_text(exc)) <= 2_100


class TestRetryPolicy:
    def test_retry_policy_instance_returned_as_is(self):
        policy = RetryPolicy(max_retries=9)
        assert RetryPolicy.from_value(policy) is policy

    def test_none_yields_defaults(self):
        policy = RetryPolicy.from_value(None)
        assert policy.max_retries == 3
        assert policy.base_delay == 1.0

    def test_dict_overrides_applied(self):
        policy = RetryPolicy.from_value(
            {"max_retries": 5, "base_delay": 2.0, "jitter": 0.0}
        )
        assert policy.max_retries == 5
        assert policy.base_delay == 2.0
        assert policy.jitter == 0.0

    def test_retry_classes_converted_from_strings(self):
        policy = RetryPolicy.from_value({"retry_classes": ["rate_limit", "server"]})
        assert policy.retry_classes == frozenset(
            {ErrorClass.RATE_LIMIT, ErrorClass.SERVER}
        )

    def test_unknown_retry_class_ignored(self):
        policy = RetryPolicy.from_value({"retry_classes": ["rate_limit", "bogus"]})
        assert policy.retry_classes == frozenset({ErrorClass.RATE_LIMIT})

    def test_non_dict_non_policy_yields_defaults(self):
        assert RetryPolicy.from_value("garbage").max_retries == 3


class TestBackoffDelay:
    def test_exponential_growth_without_jitter(self):
        policy = RetryPolicy(base_delay=1.0, max_delay=100.0, jitter=0.0)
        assert backoff_delay(1, policy) == 1.0
        assert backoff_delay(2, policy) == 2.0
        assert backoff_delay(3, policy) == 4.0

    def test_capped_at_max_delay(self):
        policy = RetryPolicy(base_delay=1.0, max_delay=5.0, jitter=0.0)
        assert backoff_delay(10, policy) == 5.0

    def test_jitter_keeps_delay_within_spread(self):
        policy = RetryPolicy(base_delay=4.0, max_delay=100.0, jitter=0.25)
        for _ in range(50):
            delay = backoff_delay(1, policy)
            # base=4.0, spread=1.0 → result in [3.0, 5.0]
            assert 3.0 <= delay <= 5.0

    def test_jitter_never_returns_negative(self):
        policy = RetryPolicy(base_delay=0.01, max_delay=100.0, jitter=10.0)
        for _ in range(50):
            assert backoff_delay(1, policy) >= 0.0


class TestRetryDelay:
    @pytest.mark.parametrize(
        ("headers", "expected"),
        [
            ({"retry-after-ms": "1500", "retry-after": "10"}, 1.5),
            ({"retry-after-ms": "invalid", "retry-after": "10"}, 10.0),
            ({"retry-after": "0.5"}, 0.5),
            (
                {
                    "x-ratelimit-remaining-tokens": "0",
                    "x-ratelimit-reset-tokens": "7.5s",
                    "x-ratelimit-remaining-requests": "9",
                    "x-ratelimit-reset-requests": "1m",
                },
                7.5,
            ),
            ({"retry-after": "60"}, 60.0),
            ({"retry-after": "invalid"}, 4.0),
            ({"retry-after": "0"}, 4.0),
            ({"retry-after": "-1"}, 4.0),
            ({"retry-after": "61"}, 4.0),
            ({"retry-after": "nan"}, 4.0),
            ({"retry-after": "inf"}, 4.0),
            ({"retry-after": "Thu, 01 Jan 10000 00:00:00 GMT"}, 4.0),
            ({"retry-after": "Thu, 01 Jan 100000000000 00:00:00 GMT"}, 4.0),
            ({"retry-after-ms": "61000"}, 4.0),
            ({}, 4.0),
        ],
    )
    def test_server_delay_and_backoff_fallback(self, headers, expected):
        exc = _HTTPError(status_code=429)
        exc.response = httpx.Response(429, headers=headers)
        policy = RetryPolicy(base_delay=2, jitter=0)
        assert recovery.retry_delay(exc, 2, policy) == expected

    def test_retry_after_http_date(self, monkeypatch):
        monkeypatch.setattr(recovery, "time", SimpleNamespace(time=lambda: 0))
        exc = _HTTPError(status_code=503)
        exc.response = httpx.Response(
            503, headers={"Retry-After": "Thu, 01 Jan 1970 00:00:30 GMT"}
        )
        assert recovery.retry_delay(exc, 1, RetryPolicy(jitter=0)) == 30.0

    def test_transport_error_uses_backoff(self):
        policy = RetryPolicy(base_delay=2, jitter=0)
        assert recovery.retry_delay(TimeoutError(), 2, policy) == 4.0


class TestFormatDropPlaceholder:
    def test_placeholder_names_dropped_tools(self):
        out = format_drop_placeholder(2, 5000, ["glob", "grep"])
        assert "`glob`" in out and "`grep`" in out
        assert "5000 characters" in out
        assert "2 tool call(s)" in out

    def test_no_tool_names_shows_unknown(self):
        out = format_drop_placeholder(1, 100, [])
        assert "(unknown)" in out


class TestDropLastToolRound:
    def test_empty_messages_returns_zero(self):
        count, recovered = drop_last_tool_round([])
        assert count == 0 and recovered == []

    def test_no_tool_round_returns_zero(self):
        messages = [{"role": "user", "content": "hi"}]
        count, recovered = drop_last_tool_round(messages)
        assert count == 0
        assert recovered is messages

    def test_last_tool_round_spliced_out(self):
        messages = [
            {"role": "user", "content": "do it"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "c1", "function": {"name": "glob", "arguments": "{}"}}
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "huge result " * 100},
        ]
        count, recovered = drop_last_tool_round(messages)
        assert count == 1
        # the assistant tool-call turn + its tool result are gone
        assert all(m.get("role") != "tool" for m in recovered)
        assert not any(m.get("tool_calls") for m in recovered)
        # a synthetic user placeholder replaced them
        assert recovered[-1]["role"] == "user"
        assert "tool-result truncated" in recovered[-1]["content"]
        assert "`glob`" in recovered[-1]["content"]

    def test_messages_after_dropped_round_preserved(self):
        messages = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "c1", "function": {"name": "read", "arguments": "{}"}}
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "result"},
            {"role": "user", "content": "follow-up"},
        ]
        count, recovered = drop_last_tool_round(messages)
        assert count == 1
        # the trailing follow-up user message survives the splice
        assert recovered[-1] == {"role": "user", "content": "follow-up"}

    def test_input_messages_not_mutated(self):
        original = {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "c1", "function": {"name": "glob", "arguments": "{}"}}
            ],
        }
        messages = [original, {"role": "tool", "tool_call_id": "c1", "content": "r"}]
        drop_last_tool_round(messages)
        assert original["tool_calls"][0]["id"] == "c1"
        assert len(messages) == 2

    def test_tool_names_recovered_from_tool_messages_when_calls_lack_names(self):
        messages = [
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
            {"role": "tool", "tool_call_id": "c1", "name": "bash", "content": "r"},
        ]
        _count, recovered = drop_last_tool_round(messages)
        assert "`bash`" in recovered[-1]["content"]

    def test_tool_name_read_from_flat_call_name_field(self):
        # some providers emit tool_calls with a top-level ``name`` and no
        # nested ``function`` block
        messages = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"id": "c1", "name": "glob"}],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "r"},
        ]
        _count, recovered = drop_last_tool_round(messages)
        assert "`glob`" in recovered[-1]["content"]


class _ResponseError(Exception):
    """Exception carrying a ``response`` object with a .json() method."""

    def __init__(self, payload):
        super().__init__("error")

        class _Resp:
            def json(_self):
                return payload

        self.response = _Resp()


class TestErrorPayloadExtraction:
    def test_payload_extracted_from_response_json(self):
        exc = _ResponseError({"error": {"code": "rate_limit_exceeded"}})
        assert classify_openai_error(exc) == ErrorClass.RATE_LIMIT

    def test_response_json_without_error_key_used_directly(self):
        exc = _ResponseError({"code": "context length exceeded"})
        assert classify_openai_error(exc) == ErrorClass.OVERFLOW

    def test_response_json_raising_is_swallowed(self):
        class _BadResp(Exception):
            def __init__(self):
                super().__init__("")

                class _R:
                    def json(_s):
                        raise ValueError("not json")

                self.response = _R()

        # json() blowing up must not crash classification
        assert classify_openai_error(_BadResp()) == ErrorClass.TRANSIENT


class TestDropRoundByteAccounting:
    def test_list_content_tool_result_byte_count_in_placeholder(self):
        messages = [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "c1", "function": {"name": "grep", "arguments": "{}"}}
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "c1",
                "content": [{"type": "text", "text": "abcde"}],
            },
        ]
        count, recovered = drop_last_tool_round(messages)
        assert count == 1
        # the list-shaped tool body's text length (5) is reported
        assert "5 characters" in recovered[-1]["content"]


class TestRetryPolicyDefaults:
    def test_default_retry_classes_cover_rate_limit_server_transient(self):
        policy = RetryPolicy()
        assert ErrorClass.RATE_LIMIT in policy.retry_classes
        assert ErrorClass.SERVER in policy.retry_classes
        assert ErrorClass.TRANSIENT in policy.retry_classes
        assert ErrorClass.USER_ERROR not in policy.retry_classes
