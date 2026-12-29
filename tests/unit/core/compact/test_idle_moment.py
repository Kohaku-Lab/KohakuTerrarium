"""How long before the end of the provider's cache a compaction while idle begins."""

import pytest

from kohakuterrarium.core.compact.idle.moment import lead

_5_MIN, _HOUR = 300, 3600


@pytest.mark.parametrize(
    ("lasts", "tokens", "waited", "seconds"),
    [
        # A short cache: four of its five minutes nobody pays for anything.
        (_5_MIN, 20_000, None, 60),
        (_5_MIN, 200_000, None, 60),
        (_5_MIN, 800_000, 90, 60),
        # A long one: time for two tries at a request of that size,
        (_HOUR, 20_000, None, 60),
        (_HOUR, 200_000, None, 80),
        (_HOUR, 800_000, None, 230),
        # longer for a model that was slow just now, and never without end.
        (_HOUR, 200_000, 90, 210),
        (_HOUR, 200_000, 2, 80),
        (_HOUR, 800_000, 1000, 720),
        (12 * _HOUR, 800_000, None, 230),
    ],
)
def test_the_moment(lasts, tokens, waited, seconds):
    """Too late misses the cache and pays in full; too early pays for a short pause."""
    assert lead(lasts, tokens, waited) == seconds
