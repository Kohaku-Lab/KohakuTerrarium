"""Unit tests for :mod:`kohakuterrarium.core.token_ledger`."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from kohakuterrarium.core.compact.manager import CompactConfig
from kohakuterrarium.core.token_ledger import (
    TokenLedger,
    context_figures,
    context_window,
    empty_token_usage,
    model_context_window,
)
from kohakuterrarium.llm.cost import no_cost


def _store(slot: dict | None, name: str = "alice") -> SimpleNamespace:
    state = {} if slot is None else {f"{name}:token_usage": slot}
    return SimpleNamespace(state=state)


class TestTokenLedger:
    def test_add_accumulates_and_tracks_last_prompt(self):
        ledger = TokenLedger()
        ledger.add({"prompt_tokens": 100, "completion_tokens": 10, "cached_tokens": 40})
        ledger.add({"prompt_tokens": 150, "completion_tokens": 20})
        assert ledger.totals() == {
            "prompt": 250,
            "completion": 30,
            "cached": 40,
            "total": 280,
            **no_cost(),
            "unpriced_tokens": 280,
        }
        assert ledger.context_tokens == 150

    def test_seed_reads_persisted_slot_once_per_store(self):
        ledger = TokenLedger()
        store = _store(
            {
                "total_input_tokens": 500,
                "total_output_tokens": 50,
                "total_cached_tokens": 5,
                "last_prompt_tokens": 120,
            }
        )
        ledger.seed(store, "alice")
        ledger.add({"prompt_tokens": 10, "completion_tokens": 1})
        ledger.seed(store, "alice")
        assert ledger.totals()["prompt"] == 510
        assert ledger.totals()["completion"] == 51
        assert ledger.context_tokens == 10

    def test_seed_accepts_event_shaped_slot(self):
        ledger = TokenLedger()
        ledger.seed(_store({"prompt_tokens": 7, "completion_tokens": 3}), "alice")
        assert ledger.totals() == {
            "prompt": 7,
            "completion": 3,
            "cached": 0,
            "total": 10,
            **no_cost(),
            "unpriced_tokens": 10,
        }

    def test_each_call_costs_what_its_model_does(self):
        ledger = TokenLedger()
        call = {"prompt_tokens": 1_000_000}
        opus = SimpleNamespace(provider_name="anthropic", model="claude-opus-5-6")
        codex = SimpleNamespace(provider_name="codex", model="claude-sonnet-5-6")
        assert ledger.add(call, opus)["cost_usd"] == 4
        assert ledger.add(call, codex)["covered_usd"] == 2
        totals = ledger.totals()
        assert (totals["cost_usd"], totals["covered_usd"]) == (6, 2)
        assert totals["covered_tokens"] == 1_000_000

    def test_totals_saved_without_a_cost_are_estimated_once(self):
        opus = SimpleNamespace(provider_name="anthropic", model="claude-opus-5-6")
        ledger = TokenLedger()
        ledger.seed(_store({"total_output_tokens": 100_000}), "alice", opus)
        assert ledger.totals()["cost_usd"] == 2
        saved = {"total_output_tokens": 100_000, "cost_usd": 0.5}
        ledger = TokenLedger()
        ledger.seed(_store(saved), "alice", opus)
        assert ledger.totals()["cost_usd"] == 0.5

    def test_new_store_merges_field_wise_maximum(self):
        ledger = TokenLedger()
        ledger.seed(_store({"total_input_tokens": 300}), "alice")
        ledger.add({"prompt_tokens": 50, "completion_tokens": 5})
        ledger.seed(
            _store({"total_input_tokens": 200, "total_output_tokens": 90}), "alice"
        )
        assert ledger.totals()["prompt"] == 350
        assert ledger.totals()["completion"] == 90

    def test_reset_context_survives_reseed(self):
        ledger = TokenLedger()
        ledger.add({"prompt_tokens": 9000})
        ledger.reset_context()
        ledger.seed(_store({"last_prompt_tokens": 9000}), "alice")
        assert ledger.context_tokens == 0

    def test_seed_ignores_missing_slot_and_broken_store(self):
        ledger = TokenLedger()
        ledger.seed(_store(None), "alice")
        broken = SimpleNamespace(state=None)
        ledger.seed(broken, "alice")
        ledger.seed(None, "alice")
        assert ledger.totals() == empty_token_usage()


class TestContextWindow:
    @pytest.mark.parametrize(
        ("of_model", "compacting", "window"),
        [
            (200_000, {"max_tokens": 100_000, "threshold": 0.8}, (200_000, 80_000)),
            (None, {"max_tokens": 64_000, "threshold": 0.5}, (64_000, 32_000)),
            (8000, None, (8000, 0)),
        ],
    )
    def test_the_window_of_the_model_and_where_compaction_starts(
        self, of_model, compacting, window
    ):
        llm = SimpleNamespace(
            **({"_profile_max_context": of_model} if of_model else {})
        )
        manager = compacting and SimpleNamespace(config=CompactConfig(**compacting))
        agent = SimpleNamespace(llm=llm, compact_manager=manager)
        assert context_window(agent) == window

    @pytest.mark.parametrize(
        "at_most,limit", [(None, 200_000), (50_000, 50_000), (190_000, 190_000)]
    )
    def test_a_conversation_is_measured_against_what_it_is_kept_to(
        self, at_most, limit
    ):
        agent = SimpleNamespace(
            llm=SimpleNamespace(_profile_max_context=200_000),
            compact_manager=SimpleNamespace(
                config=CompactConfig(max_tokens=200_000, at_most=at_most)
            ),
        )
        figures = context_figures(agent)
        assert (figures["max_context"], figures["context_limit"]) == (200_000, limit)


@pytest.mark.parametrize(
    ("agent", "window"),
    [
        (SimpleNamespace(llm=SimpleNamespace(_profile_context_window=10)), 10),
        (SimpleNamespace(llm=SimpleNamespace(_profile_context_window=0)), None),
        (SimpleNamespace(llm=SimpleNamespace()), None),
        (SimpleNamespace(), None),
        (MagicMock(), None),
    ],
)
def test_a_model_without_a_known_window_says_so(agent, window):
    assert model_context_window(agent) == window
