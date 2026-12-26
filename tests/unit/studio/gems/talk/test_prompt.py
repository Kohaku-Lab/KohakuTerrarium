"""``studio/gems/talk/prompt.py``."""

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import RHYTHMS, GemSettings
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM, prompt


def test_what_the_user_set_is_in_it_and_nothing_empty():
    bare = prompt(Gem(id="ruby", name="Ruby Red"), "C:/own/{x}")
    assert "What you are for" not in bare and "special attention" not in bare
    assert "every project of this KT, new ones too" in bare
    assert "files anywhere on this machine" in bare
    kept = prompt(Gem(id="ruby", name="Ruby"), "", everywhere=False)
    assert "anywhere" not in kept and "the account of your user" in kept
    assert "`gem/ruby-red`" in bare and "worktree in C:/own/{x}," in bare
    assert "stop it" in bare, "what it started does not run for ever"
    gem = Gem(id="ruby", name="Ruby", purpose=" tidy ", looks_after=["C:/a", "C:/b"])
    gem.settings = GemSettings(own_ideas="in_place", rhythm="patrol")
    full = prompt(gem, "C:/own")
    assert "in the words of your user: tidy\n" in full and "- C:/a\n- C:/b" in full
    assert "Look there first; it is no limit" in full
    assert "files anywhere on this machine" in full
    assert "gem/" not in full and RHYTHM["patrol"] in full
    assert set(RHYTHM) == set(RHYTHMS)


def test_other_gems_are_named_only_where_there_are_some():
    gem = Gem(id="ruby", name="Ruby")
    assert "Other Gems" not in prompt(gem, "")
    assert "look after this KT too: Jade, Opal." in prompt(
        gem, "", others=["Jade", "Opal"]
    )


def test_it_is_the_same_at_every_wake():
    gem = Gem(id="ruby", name="Ruby")
    before = prompt(gem, "C:/own")
    gem.state = GemState(last_wake=5, failures=3, error="x", chosen_at=9)
    assert prompt(gem, "C:/own") == before


def test_braces_of_the_user_are_words():
    gem = Gem(id="ruby", name="Ruby", purpose="keep {name} {0}")
    assert "keep {name} {0}" in prompt(gem, "C:/own")
