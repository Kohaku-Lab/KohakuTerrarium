"""Unit tests for :mod:`kohakuterrarium.errors`."""

import pytest

from kohakuterrarium.errors import NotFoundError, error_text


@pytest.mark.parametrize(
    "exc, said",
    [
        (KeyError("channel 'ch1' is gone"), "channel 'ch1' is gone"),
        (KeyError(KeyError("twice").args[0]), "twice"),
        (KeyError(), ""),
        (NotFoundError("no 'x'"), "no 'x'"),
        (ValueError("a\\b"), "a\\b"),
        (OSError(2, "missing"), "[Errno 2] missing"),
    ],
)
def test_error_text_has_no_quotes_around_it(exc, said):
    assert error_text(exc) == said
