"""``studio/gems/record/former.py``: a Gem from the file of an earlier KT."""

import pytest

from kohakuterrarium.studio.gems.record.model import Gem

FILLED_IN = "顧好這個 KT，找出能變好的地方，然後去做。"


@pytest.mark.parametrize(
    ("purpose", "ideas", "words"),
    [
        (FILLED_IN, "branch", ""),
        (f"{FILLED_IN} Be brief.", "branch", f"{FILLED_IN} Be brief."),
        ("Water the plants.", None, "Water the plants."),
        ("Water the plants.", "in_place", "Water the plants.\n{said}"),
        (FILLED_IN, "in_place", "{said}"),
    ],
)
def test_only_words_of_the_user_and_what_they_chose_stay(purpose, ideas, words):
    settings = {"rhythm": "patrol"} | ({"own_ideas": ideas} if ideas else {})
    saved = {"id": "ruby", "purpose": purpose, "settings": settings}
    gem = Gem.from_dict(saved)
    said = gem.purpose.splitlines()[-1] if ideas == "in_place" else ""
    assert gem.purpose == words.format(said=said)
    assert gem.settings.rhythm == "patrol"
    # Saved and loaded again, nothing is added a second time.
    assert Gem.from_dict(gem.to_dict()) == gem
