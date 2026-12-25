"""Whether something typed is seen: a blinking caret is no letter."""

import pytest
from PIL import Image, ImageDraw

from kohakuterrarium.screen.effect import seconds_for, seen, shows, written


@pytest.mark.parametrize(
    ("box", "is_letter"),
    [((20, 10, 27, 20), True), ((20, 10, 21, 25), False), (None, False)],
)
def test_a_letter_is_told_from_a_caret(box, is_letter):
    before = Image.new("RGB", (100, 40), "white")
    now = before.copy()
    if box:
        ImageDraw.Draw(now).rectangle(box, fill="black")
    assert written(before, now) is is_letter


@pytest.mark.parametrize(
    ("step", "is_seen"),
    [
        ({"do": "key", "keys": "ctrl+Left"}, True),
        ({"do": "key", "keys": "f7"}, False),
        ({"do": "type", "text": "l"}, False),
    ],
)
def test_a_caret_elsewhere_is_the_effect_of_a_key_that_moves_it(step, is_seen):
    before = Image.new("RGB", (100, 40), "white")
    now = before.copy()
    ImageDraw.Draw(now).rectangle((20, 10, 21, 25), fill="black")
    assert seen(step, before, now) is is_seen


def test_another_size_counts_as_a_change():
    assert written(Image.new("RGB", (9, 9)), Image.new("RGB", (9, 10)))


def test_a_slow_program_is_looked_at_until_it_draws():
    before, after = Image.new("RGB", (100, 40), "white"), Image.new("RGB", (100, 40))
    slow = iter([before, before, before, after])
    assert shows(before, lambda: next(slow), seconds=60)
    assert not shows(before, lambda: before, seconds=0)


@pytest.mark.parametrize(
    ("step", "is_looked_at"),
    [
        ({"do": "key", "keys": "ctrl+v"}, True),
        ({"do": "key", "keys": "Ctrl + C"}, False),
        ({"do": "type", "text": "a"}, True),
        ({"do": "type", "text": " \n"}, False),
        ({"do": "click", "x": 1, "y": 1}, False),
    ],
)
def test_what_shows_nothing_in_any_program_is_not_looked_at(step, is_looked_at):
    assert (seconds_for(step) > 0) is is_looked_at
