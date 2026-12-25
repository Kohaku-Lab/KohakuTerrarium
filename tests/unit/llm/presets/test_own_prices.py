"""Which price holds for a model that the user gave one: his, or that of its maker."""

import pytest

from kohakuterrarium.llm.presets.own_prices import known_price, own_prices_mark
from kohakuterrarium.llm.presets.prices import price_of
from kohakuterrarium.llm.profiles.resolve import save_backend, save_profile
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset

KNOWN = price_of("gpt-6-sol").rates.input


@pytest.mark.parametrize(
    ("asked", "costs"),
    [
        (("big-one-70b", "my-server"), 0.4),
        (("my-server/big-one@size=small",), 0.4),
        (("my-server/big-one-70b",), 0.4),
        (("Big-One-70B",), 0.4),
        (("big-one-70b", "openai"), None),
        # What a server of the user's own sells under a known name has his price there.
        (("gpt-6-sol", "my-server"), 9),
        (("gpt-6-sol", "openai"), KNOWN),
        (("gpt-6-sol",), KNOWN),
    ],
)
def test_a_price_of_the_users_holds_for_the_model_at_its_provider(asked, costs):
    save_backend(LLMBackend("my-server", "openai", base_url="http://127.0.0.1:1/v1"))
    before = own_prices_mark()
    for name, model, cost in (("big.one", "big-one-70b", 0.4), ("sol", "gpt-6-sol", 9)):
        price = {"input": cost, "output": 2.0}
        save_profile(LLMPreset(name, model, "my-server", price=price))
    assert own_prices_mark() != before
    found = known_price(*asked)
    assert (found and found.rates.input) == costs
    assert bool(found and found.is_own) == (costs in (0.4, 9))
