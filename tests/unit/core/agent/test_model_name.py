"""Unit tests for :mod:`kohakuterrarium.core.agent.model_name`."""

from kohakuterrarium.core.agent.model_name import find_model_name
from kohakuterrarium.llm.profiles.resolve import set_default_model


def test_a_request_finds_its_own_model_then_the_default_then_none():
    assert find_model_name({}) == ""
    set_default_model("openrouter/mimo-v2.6-pro")
    assert find_model_name({}) == "openrouter/mimo-v2.6-pro"
    assert find_model_name({"llm": "anthropic/claude-opus-4.7"}) == (
        "anthropic/claude-opus-4.7"
    )
    assert find_model_name({"llm": "nobody/knows-this"}) == ""
