"""Unit tests for ``llm/recovery/outcome.py``: which errors are policy decisions."""

import pytest

from kohakuterrarium.llm.recovery.errors import ErrorClass, classify_openai_error
from kohakuterrarium.llm.recovery.outcome import (
    context_window_filled,
    declined_by_error,
    output_limit_reached,
)


class ProviderError(Exception):
    def __init__(self, body):
        super().__init__("provider error")
        self.body = body


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ({"code": "content_filter"}, "content_filter"),
        ({"error": {"code": "cyber_policy"}}, "cyber_policy"),
        ({"code": "misalignment_policy_violation"}, "misalignment_policy_violation"),
        ({"code": 403, "metadata": {"error_type": "refusal"}}, "refusal"),
    ],
)
def test_documented_policy_codes_are_declined_and_not_retried(body, reason):
    declined = declined_by_error(ProviderError(body), "m")
    assert declined.reason == reason and declined.keep_text
    assert classify_openai_error(declined) is ErrorClass.USER_ERROR


@pytest.mark.parametrize(
    "body",
    [
        None,
        "content_filter",
        {},
        {"code": None, "metadata": None},
        {"code": 403},
        {"code": 403, "metadata": {"error_type": "permission_denied"}},
        {"code": "invalid_prompt", "message": "refusal"},
        {"code": ["content_filter"], "metadata": {"error_type": ["refusal"]}},
        {"code": "CONTENT_FILTER"},
    ],
)
def test_every_other_error_is_left_to_the_caller(body):
    assert declined_by_error(ProviderError(body), "m") is None


def test_only_a_filled_context_window_asks_for_context_recovery():
    filled = context_window_filled("m", "model_context_window_exceeded")
    assert classify_openai_error(filled) is ErrorClass.OVERFLOW
    limited = output_limit_reached("m", "length", 10)
    assert classify_openai_error(limited) is ErrorClass.USER_ERROR
