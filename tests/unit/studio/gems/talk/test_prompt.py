"""``studio/gems/talk/prompt.py``."""

from kohakuterrarium.studio.gems.record.model import Gem, GemState
from kohakuterrarium.studio.gems.record.settings import RHYTHMS, GemSettings
from kohakuterrarium.studio.gems.talk.prompt import RHYTHM, prompt


def test_what_the_user_set_is_in_it_and_nothing_empty():
    bare = prompt(Gem(id="ruby", name="Ruby Red"), "C:/own/{x}")
    for absent in ("What you are for", "special attention", "Other Gems"):
        assert absent not in bare
    assert "files anywhere on this machine" in bare
    assert "`gem/ruby-red`" in bare and "worktree in C:/own/{x}," in bare
    gem = Gem(id="ruby", name="Ruby", purpose=" keep {name} {0} ")
    gem.looks_after = ["C:/a", "C:/b"]
    gem.settings = GemSettings(own_ideas="in_place", rhythm="patrol")
    full = prompt(gem, "C:/own", everywhere=False, others=["Jade", "Opal"])
    assert "of your user: keep {name} {0}\n" in full and "- C:/a\n- C:/b" in full
    assert "anywhere" not in full and "the account of your user" in full
    assert "look after this KT too: Jade, Opal." in full
    assert "gem/" not in full and RHYTHM["patrol"] in full
    assert set(RHYTHM) == set(RHYTHMS)


def test_it_is_the_same_at_every_wake():
    gem = Gem(id="ruby", name="Ruby")
    before = prompt(gem, "C:/own")
    gem.state = GemState(last_wake=5, failures=3, error="x", chosen_at=9)
    assert prompt(gem, "C:/own") == before
