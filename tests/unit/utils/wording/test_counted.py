import pytest

from kohakuterrarium.utils.wording.counted import counted


@pytest.mark.parametrize(
    ("count", "noun", "text"),
    [
        (0, "fork", "0 forks"),
        (1, "creature", "1 creature"),
        (2, "sub-agent", "2 sub-agents"),
    ],
)
def test_the_noun_follows_the_number(count, noun, text):
    assert counted(count, noun) == text
