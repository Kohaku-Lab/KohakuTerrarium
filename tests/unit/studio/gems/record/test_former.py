"""``studio/gems/record/former.py``: a Gem from the file of an earlier KT."""

import pytest

from kohakuterrarium.studio.gems.record.model import Gem

FILLED_IN = "顧好這個 KT，找出能變好的地方，然後去做。"


@pytest.mark.parametrize(
    ("purpose", "words"),
    [
        (FILLED_IN, ""),
        (f"{FILLED_IN} Be brief.", f"{FILLED_IN} Be brief."),
        ("Water the plants.", "Water the plants."),
    ],
)
def test_only_words_of_the_user_stay(purpose, words):
    settings = {"rhythm": "patrol", "own_ideas": "in_place"}
    saved = {"id": "ruby", "purpose": purpose, "settings": settings}
    gem = Gem.from_dict(saved)
    assert gem.purpose == words
    assert (gem.settings.rhythm, gem.settings.own_ideas) == ("patrol", "in_place")
    assert Gem.from_dict(gem.to_dict()) == gem
