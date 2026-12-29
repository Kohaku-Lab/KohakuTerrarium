"""``studio/gems/talk/prompt.py``."""

import pytest

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import RHYTHMS, GemSettings
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM, prompt

BROWSER, COMPUTER = "a browser", "a computer"


def test_what_the_user_set_is_in_it_and_nothing_empty():
    bare = prompt(Gem(id="ruby", name="Ruby Red", purpose=" "))
    for absent in (
        "own words",
        "care most",
        "Other Gems",
        "sticker",
        "figure",
        "\n\n\n",
    ):
        assert absent not in bare
    gem = Gem(id="ruby", name="Ruby", purpose=" keep {name} {0} ")
    gem.looks_after = ["C:/a", "C:/b"]
    gem.settings = GemSettings(rhythm="patrol")
    full = prompt(gem, others=["Jade", "Opal"], stickers=True, acts=["wave"])
    assert "keep {name} {0}\n" in full and "C:/a, C:/b" in full
    assert "Jade, Opal" in full and "[sticker: " in full and ": wave." in full
    assert RHYTHM["patrol"] in full and set(RHYTHM) == set(RHYTHMS)


@pytest.mark.parametrize("browser", [True, False])
@pytest.mark.parametrize("computer", [True, False])
def test_it_speaks_only_of_the_screens_it_has(browser, computer):
    text = prompt(Gem(id="ruby", name="Ruby"), browser=browser, computer=computer)
    assert (BROWSER in text, COMPUTER in text) == (browser, computer)
    assert ("take over" in text) == (browser or computer)


def test_it_is_the_same_at_every_wake():
    gem = Gem(id="ruby", name="Ruby")
    before = prompt(gem)
    gem.state = GemState(last_wake=5, failures=3, error="x", chosen_at=9)
    assert prompt(gem) == before
