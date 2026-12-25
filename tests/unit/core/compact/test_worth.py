"""Which of the two ways to a summary costs less."""

import types

import pytest

from kohakuterrarium.core.compact.worth import Sizes, cheaper_behind


@pytest.mark.parametrize(
    ("model", "cached", "text", "from_cache"),
    [
        # A twentieth of the price for what is cached: many words are read there,
        ("claude-opus-5-6", 60_000, 20_000, True),
        # and a text that is short without its long tool results is sent anew.
        ("claude-opus-5-6", 60_000, 3_000, False),
        ("claude-opus-5-6", 0, 60_000, False),
        # Without a known price a cached token counts as half of one.
        ("home-made", 60_000, 40_000, True),
        ("home-made", 60_000, 20_000, False),
    ],
)
def test_the_cheaper_way(model, cached, text, from_cache):
    """The other one would cost several times as much, unseen."""
    sizes = Sizes(whole=61_000, cached=cached, asking=1_000, answer=4_000, text=text)
    llm = types.SimpleNamespace(provider_name="anthropic", model=model)
    assert cheaper_behind(llm, sizes) is from_cache
