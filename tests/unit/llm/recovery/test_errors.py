"""What an error of a provider is taken for, and what follows: waiting or a shorter request."""

import asyncio
from copy import deepcopy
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


class RemoteProtocolError(Exception):
    pass


_HTML_413 = "<html><title>413 Request Entity Too Large</title></html>"


def _too_big_for_a_frame():
    exc = _HTTPError("frame refused")
    exc.oversize = True
    return exc


def _answered(read_json):
    exc = _HTTPError()
    exc.response = SimpleNamespace(json=read_json)
    return exc


def _no_json():
    raise ValueError("not json")


def _anthropic_body(kind, message):
    return {"type": "error", "error": {"type": kind, "message": message}}


_PROMPT_TOO_LONG = _anthropic_body(
    "invalid_request_error", "prompt is too long: 1039019 tokens > 1000000 maximum"
)
_OUTPUT_TOO_LONG = _anthropic_body(
    "invalid_request_error",
    "input length and `max_tokens` exceed context limit: "
    "990000 + 32000 > 1000000, decrease input length or `max_tokens`",
)
_TOO_MANY_BYTES = _anthropic_body(
    "request_too_large", "Request exceeds the maximum allowed number of bytes."
)

CLASSES = {
    ErrorClass.TRANSIENT: [
        asyncio.TimeoutError(),
        TimeoutError(),
        _HTTPError("connection reset by peer"),
        # The request died before the server answered.
        _HTTPError("weird dns failure"),
        RemoteProtocolError(),
        _answered(_no_json),
    ],
    ErrorClass.OVERSIZE: [
        _HTTPError(status_code=413),
        _HTTPError(_HTML_413, 413),
        _HTTPError("received 1009 (message too big); then sent 1009"),
        _HTTPError("Payload Too Large", 400),
        _HTTPError("413 Content Too Large"),
        _HTTPError("Error code: 413", 413, _TOO_MANY_BYTES),
        _HTTPError("Request payload too large", 400),
        _HTTPError("Entity too large", 400),
        # The SDK does not fold a body that is no JSON into its message.
        _HTTPError("Error code: 400", 400, _HTML_413),
        _too_big_for_a_frame(),
    ],
    ErrorClass.OVERFLOW: [
        _HTTPError("context_length_exceeded: too many tokens", 413),
        _HTTPError("request too large: image exceeds context", 413),
        _HTTPError("this model's maximum context length is 8192", 400),
        _HTTPError(f"Error code: 400 - {_PROMPT_TOO_LONG}", 400, _PROMPT_TOO_LONG),
        _HTTPError(f"Error code: 400 - {_OUTPUT_TOO_LONG}", 400, _OUTPUT_TOO_LONG),
        _HTTPError(
            "The input token count (1200000) exceeds the maximum number of "
            "tokens allowed (1048576).",
            400,
        ),
        _HTTPError(body={"error": {"code": "context_length_exceeded"}}),
        _answered(lambda: {"code": "context length exceeded"}),
    ],
    ErrorClass.CONTENT: [
        _HTTPError("Invalid image data", 400),
        _HTTPError("Error code: 400", 400, {"error": {"code": "invalid_image_format"}}),
        _HTTPError("messages.3.content.1.image.source.base64: image exceeds 5 MB", 400),
        _HTTPError("Could not process image", 400),
        _HTTPError(
            "Exceeded maximum number of images (50) allowed in the request", 400
        ),
        _HTTPError(
            "Invalid 'input[12].output': string too long. Expected a string "
            "with maximum length 10485760",
            400,
        ),
        _HTTPError(
            "You uploaded an unsupported image. Please make sure your image is "
            "below 20 MB in size",
            400,
        ),
        _HTTPError(
            "At least one of the image dimensions exceed max allowed size for "
            "many-image requests: 2000 pixels",
            400,
        ),
    ],
    ErrorClass.RATE_LIMIT: [
        _HTTPError(status_code=429),
        _HTTPError("too many requests, slow down"),
        _answered(lambda: {"error": {"code": "rate_limit_exceeded"}}),
    ],
    ErrorClass.SERVER: [_HTTPError(status_code=503)],
    ErrorClass.USER_ERROR: [
        _HTTPError(status_code=401),
        _HTTPError(status_code=404),
        _HTTPError("Unrecognized request argument: temperature", 400),
        _HTTPError("Cannot load local files without --allowed-local-media-path", 500),
        _HTTPError("cannot load local files from file://", 500),
        # The name of a missing file is not read as the words of a server.
        MediaReferenceError("Required local media is unavailable: missing.png"),
        MediaReferenceError("Required local media is unavailable: invalid_image.png"),
        MediaReferenceError("Required local media is unavailable: timeout.png"),
        MediaReferenceError(
            "Required local media is unavailable: context_length_exceeded.png"
        ),
    ],
    ErrorClass.UNKNOWN: [
        _HTTPError(status_code=302),
        TypeError("create() got an unexpected keyword argument 'temperature'"),
        AttributeError("'NoneType' object has no attribute 'content'"),
        NameError("name 'x' is not defined"),
        NotImplementedError(),
    ],
}


class TestClassifyOpenAIError:
    @pytest.mark.parametrize(
        ("exc", "expected"),
        [
            pytest.param(exc, expected, id=f"{expected.value}-{at}")
            for expected, errors in CLASSES.items()
            for at, exc in enumerate(errors)
        ],
    )
    def test_what_an_error_is(self, exc, expected):
        assert classify_openai_error(exc) == expected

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


class TestProviderErrorText:
    @pytest.mark.parametrize(
        ("body", "said"),
        [
            (_HTML_413, [_HTML_413]),
            (b"413 Request Entity Too Large", ["413 Request Entity Too Large"]),
            (
                {"error": {"message": "string too long", "type": "invalid_request"}},
                ["string too long", "invalid_request"],
            ),
        ],
    )
    def test_the_body_reaches_the_diagnostic_text(self, body, said):
        text = provider_error_text(_HTTPError("Error code: 413", 413, body))
        assert all(words in text for words in said)
        assert "{'error'" not in text

    def test_message_carries_an_exception_without_a_body_or_payload(self):
        # The note goes to the model, so no SDK class name leaks into it.
        exc = _HTTPError("connection reset", 500)
        assert provider_error_text(exc) == "connection reset"

    def test_a_huge_body_is_bounded(self):
        exc = _HTTPError("Error code: 413", 413, "x" * 10_000)
        assert len(provider_error_text(exc)) <= 2_100


class TestRetryPolicy:
    @pytest.mark.parametrize(
        ("value", "policy"),
        [
            (RetryPolicy(max_retries=9), RetryPolicy(max_retries=9)),
            (None, RetryPolicy()),
            ("garbage", RetryPolicy()),
            (
                {"max_retries": 5, "base_delay": 2.0, "jitter": 0.0},
                RetryPolicy(max_retries=5, base_delay=2.0, jitter=0.0),
            ),
            (
                {"retry_classes": ["rate_limit", "server", "bogus"]},
                RetryPolicy(
                    retry_classes=frozenset({ErrorClass.RATE_LIMIT, ErrorClass.SERVER})
                ),
            ),
        ],
    )
    def test_a_policy_from_the_settings(self, value, policy):
        assert RetryPolicy.from_value(value) == policy

    def test_what_is_asked_again_when_nothing_is_set(self):
        policy = RetryPolicy()
        assert (policy.max_retries, policy.base_delay) == (3, 1.0)
        assert policy.retry_classes == {
            ErrorClass.RATE_LIMIT,
            ErrorClass.SERVER,
            ErrorClass.TRANSIENT,
        }


class TestBackoffDelay:
    @pytest.mark.parametrize(
        ("attempt", "delay"), [(1, 1.0), (2, 2.0), (3, 4.0), (10, 5.0)]
    )
    def test_each_wait_is_twice_as_long_up_to_the_longest(self, attempt, delay):
        policy = RetryPolicy(base_delay=1.0, max_delay=5.0, jitter=0.0)
        assert backoff_delay(attempt, policy) == delay

    @pytest.mark.parametrize(
        ("base", "jitter", "least", "most"),
        [(4.0, 0.25, 3.0, 5.0), (0.01, 10.0, 0.0, 0.11)],
    )
    def test_jitter_keeps_delay_within_spread(self, base, jitter, least, most):
        policy = RetryPolicy(base_delay=base, max_delay=100.0, jitter=jitter)
        for _ in range(50):
            assert least <= backoff_delay(1, policy) <= most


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


def _round(call, content="r", **answer):
    return [
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", **call}]},
        {"role": "tool", "tool_call_id": "c1", "content": content, **answer},
    ]


class TestDropLastToolRound:
    def test_the_note_names_every_dropped_tool(self):
        out = format_drop_placeholder(2, 5000, ["glob", "grep"])
        assert "`glob`" in out and "`grep`" in out
        assert "5000 characters" in out
        assert "2 tool call(s)" in out

    @pytest.mark.parametrize("messages", [[], [{"role": "user", "content": "hi"}]])
    def test_without_a_tool_round_nothing_changes(self, messages):
        count, recovered = drop_last_tool_round(messages)
        assert count == 0
        assert recovered is messages

    @pytest.mark.parametrize(
        ("dropped", "told"),
        [
            (
                _round({"function": {"name": "glob"}}, "x" * 1200),
                ["`glob`", "1200 characters"],
            ),
            (
                _round(
                    {"function": {"name": "grep"}}, [{"type": "text", "text": "abcde"}]
                ),
                ["`grep`", "5 characters"],
            ),
            # Some providers write the name of a call beside its id.
            (_round({"name": "glob"}), ["`glob`"]),
            (_round({}, name="bash"), ["`bash`"]),
            (_round({}), ["(unknown)"]),
        ],
    )
    def test_a_note_in_its_place_names_what_is_gone(self, dropped, told):
        asked = {"role": "user", "content": "do it"}
        later = {"role": "user", "content": "follow-up"}
        messages = [asked, *dropped, later]
        before = deepcopy(messages)
        count, recovered = drop_last_tool_round(messages)
        assert count == 1
        assert messages == before
        assert (recovered[0], recovered[-1]) == (asked, later)
        [note] = recovered[1:-1]
        assert note["role"] == "user"
        assert "tool-result truncated" in note["content"]
        assert "1 tool call(s)" in note["content"]
        assert all(words in note["content"] for words in told)
