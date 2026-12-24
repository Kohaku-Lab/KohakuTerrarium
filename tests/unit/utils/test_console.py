"""Unit tests for :mod:`kohakuterrarium.utils.console`."""

import io
import os

from kohakuterrarium.utils.console import is_terminal


def test_nothing_to_read_is_no_terminal():
    """On Windows ``NUL`` says of itself that it is one."""
    with open(os.devnull, encoding="utf-8") as empty:
        assert not is_terminal(empty)
    closed = io.StringIO()
    closed.close()
    assert not any(map(is_terminal, (None, io.StringIO(), closed)))
