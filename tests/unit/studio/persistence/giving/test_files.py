"""Which file of a folder a Pearl means: never one outside of it."""

import pytest

from kohakuterrarium.studio.persistence.giving.files import place_below

HERE, THERE = "/home/mia/ferns", "C:\\Users\\mia\\ferns"


@pytest.mark.parametrize(
    "folder, name, place",
    [
        (HERE, "./pics//my%20fern.png", "pics/my fern.png"),
        (HERE, "/home/mia/ferns/a.png", "a.png"),
        (THERE, "pics\\a.png", "pics/a.png"),
        (THERE, "c:/users/MIA/ferns/pics/a.png", "pics/a.png"),
        (HERE, "/home/mia/fernsnot/a.png", None),
        (HERE, "/home/mia/ferns/../key.png", None),
        (THERE, "D:/a.png", None),
        (HERE, "pics/%2e%2e/%2e%2e/key.png", None),
        (HERE, "..\\key.png", None),
        (HERE, "~/key.png", None),
        ("", "/etc/a.png", None),
    ],
)
def test_a_picture_lies_in_the_folder_or_does_not_come_along(folder, name, place):
    assert place_below(folder, name) == place
