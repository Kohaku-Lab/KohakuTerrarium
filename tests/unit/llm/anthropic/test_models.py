"""Unit tests for ``llm/anthropic/models.py``: what each Claude model accepts."""

import pytest

from kohakuterrarium.llm.anthropic.models import (
    claude_version,
    fit_thinking,
    model_accepts_sampling,
    model_accepts_thinking,
)


class TestClaudeVersion:
    @pytest.mark.parametrize(
        ("model", "version"),
        [
            ("claude-opus-5-6", ("opus", (5, 6))),
            ("anthropic.claude-sonnet-5-6", ("sonnet", (5, 6))),
            ("claude-opus-4-20250514", ("opus", (4, 0))),
            ("claude-3-5-sonnet-20241022", None),
            ("claude-mythos-preview", None),
            ("glm-5.3", None),
            (None, None),
        ],
    )
    def test_family_and_version(self, model, version):
        assert claude_version(model) == version


class TestModelAcceptsSampling:
    @pytest.mark.parametrize(
        "model",
        [
            "claude-opus-4-7",
            "claude-opus-4-8",
            "claude-opus-5",
            "claude-opus-5-5",
            "claude-opus-5-5-20260401",
            "claude-opus-5-6",
            "claude-sonnet-5",
            "claude-sonnet-5-5",
            "claude-sonnet-5-6",
            "claude-haiku-5-5",
            "claude-fable-5",
            "claude-fable-5-1",
            "claude-mythos-5-1",
            "anthropic.claude-opus-4-8",
        ],
    )
    def test_rejecting_models(self, model):
        assert model_accepts_sampling(model) is False

    @pytest.mark.parametrize(
        "model",
        [
            "claude-opus-4-6",
            "claude-opus-4-1-20250805",
            "claude-opus-4",
            "claude-sonnet-4-6",
            "claude-sonnet-4-5-20250929",
            "claude-haiku-4-5",
            "claude-haiku-4-5-20251001",
            "claude-3-5-sonnet-20241022",
            "claude-3-opus-20240229",
        ],
    )
    def test_accepting_models(self, model):
        assert model_accepts_sampling(model) is True

    @pytest.mark.parametrize(
        "model", ["kimi-for-coding", "glm-5.3", "MiniMax-M2", "", None]
    )
    def test_non_claude_ids_pass_through(self, model):
        assert model_accepts_sampling(model) is True


# The documented table: adaptive, disabled, enabled, between_tools.
THINKING_TABLE = {
    "claude-fable-5-2": (True, False, False, False),
    "claude-mythos-5": (True, False, False, False),
    "claude-opus-5-6": (True, False, False, False),
    "claude-sonnet-5-6": (True, False, False, False),
    "claude-opus-5-5": (True, False, False, False),
    "claude-sonnet-5-5": (True, False, False, True),
    "claude-haiku-5-5": (True, True, False, False),
    "claude-opus-5": (True, True, False, False),
    "claude-sonnet-5": (True, True, False, False),
    "claude-opus-4-8": (True, True, False, False),
    "claude-opus-4-6": (True, True, True, False),
    "claude-sonnet-4-6": (True, True, True, False),
    "claude-haiku-4-5": (True, True, True, False),
    "MiniMax-M3": (True, True, True, True),
}


class TestThinking:
    @pytest.mark.parametrize("model", THINKING_TABLE)
    def test_accepted_types(self, model):
        kinds = ("adaptive", "disabled", "enabled", "between_tools")
        accepted = tuple(model_accepts_thinking(model, kind) for kind in kinds)
        assert accepted == THINKING_TABLE[model]

    @pytest.mark.parametrize("kind", ["disabled", "between_tools"])
    def test_thinking_off_becomes_adaptive_at_low_effort(self, kind):
        extra = {"thinking": {"type": kind}, "custom": 1}
        assert fit_thinking("claude-sonnet-5-6", extra) == {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "low"},
            "custom": 1,
        }
        assert extra == {"thinking": {"type": kind}, "custom": 1}

    def test_a_configured_effort_is_kept(self):
        extra = {
            "thinking": {"type": "disabled"},
            "output_config": {"effort": "high", "format": {}},
        }
        fitted = fit_thinking("claude-opus-5-6", extra)
        assert fitted["output_config"] == {"effort": "high", "format": {}}

    def test_a_token_budget_becomes_adaptive_and_keeps_its_display(self):
        budget = {"type": "enabled", "budget_tokens": 8000, "display": "summarized"}
        assert fit_thinking("claude-opus-5-6", {"thinking": budget}) == {
            "thinking": {"type": "adaptive", "display": "summarized"}
        }

    @pytest.mark.parametrize(
        ("model", "extra"),
        [
            ("claude-opus-5-6", {}),
            ("claude-opus-5-6", {"thinking": {"type": "adaptive"}}),
            ("claude-sonnet-5-5", {"thinking": {"type": "between_tools"}}),
            ("claude-haiku-4-5", {"thinking": {"type": "enabled"}}),
            ("glm-5.3", {"thinking": {"type": "disabled"}}),
        ],
    )
    def test_accepted_settings_are_returned_unchanged(self, model, extra):
        assert fit_thinking(model, extra) is extra
