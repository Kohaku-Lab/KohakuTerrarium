"""``studio/gems/talk/prompt.py``."""

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import RHYTHMS, GemSettings
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM, prompt


def test_what_the_user_set_is_in_it_and_nothing_empty():
    bare = prompt(Gem(id="ruby", name="Ruby Red"))
    assert "What you are for" not in bare and "You look after:" not in bare
    assert "`gem/ruby-red`" in bare
    gem = Gem(id="ruby", name="Ruby", purpose=" tidy ", looks_after=["C:/a", "C:/b"])
    gem.settings = GemSettings(own_ideas="in_place", rhythm="patrol")
    full = prompt(gem)
    assert "What you are for: tidy\n" in full and "- C:/a\n- C:/b" in full
    assert "gem/" not in full and RHYTHM["patrol"] in full
    assert set(RHYTHM) == set(RHYTHMS)


def test_it_is_the_same_at_every_wake():
    gem = Gem(id="ruby", name="Ruby")
    before = prompt(gem)
    gem.state = GemState(last_wake=5, failures=3, error="x", chosen_at=9)
    assert prompt(gem) == before


def test_braces_of_the_user_are_words():
    gem = Gem(id="ruby", name="Ruby", purpose="keep {name} {0}")
    assert "keep {name} {0}" in prompt(gem)
