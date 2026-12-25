"""How much of the files of one message fits, as it is said before it is sent."""

import pytest

from kohakuterrarium.core.given.fitting import fits

FITS = {"tokens": 0, "picture": 800, "heard": [1200, 32], "watched": [180, 300]}


# The page has the same table in ``whatIsGiven.test.js``.
@pytest.mark.parametrize(
    ("tokens", "files", "pictures", "sees", "known"),
    [
        (0, 1, 9, True, (1200, 180, None, None)),
        (4000, 1, 0, True, (125, 13, 5, 0)),
        (4000, 0, 8, True, (62, 6, 2, 5)),
        (4000, 2, 3, True, (37, 4, 1, 2)),
        (4000, 2, 3, False, (62, 6, None, None)),
        (100_000, 1, 2, True, (1200, 180, 123, 2)),
    ],
)
def test_the_page_and_ktui_count_the_same(tokens, files, pictures, sees, known):
    fit = fits({"pictures": sees, "fits": {**FITS, "tokens": tokens}}, files, pictures)
    assert (fit.heard, fit.watched, fit.pages, fit.pictures) == known


def test_an_older_machine_tells_no_limit():
    fit = fits({"pictures": True}, 1, 1)
    assert (fit.heard, fit.watched, fit.pages, fit.pictures) == (None,) * 4
