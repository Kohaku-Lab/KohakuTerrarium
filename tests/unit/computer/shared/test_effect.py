"""Whether something typed is seen: a blinking caret is no letter."""

import pytest
from PIL import Image, ImageDraw

from kohakuterrarium.computer.shared.effect import written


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


def test_another_size_counts_as_a_change():
    assert written(Image.new("RGB", (9, 9)), Image.new("RGB", (9, 10)))
