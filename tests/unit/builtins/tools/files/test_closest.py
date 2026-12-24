"""Unit tests for :mod:`kohakuterrarium.builtins.tools.files.closest`."""

import pytest

from kohakuterrarium.builtins.tools.files.closest import instead_of

FILE = """import re

PATTERN = re.compile(r"\\\\d+\\s*")

def total(items):
    return sum(item.count for item in items)

def mean(items):
    return total(items) / len(items)
"""


@pytest.mark.parametrize(
    ("old", "shown"),
    [
        # Backslashes written once too often or too seldom.
        ('re.compile(r"\\d+s*")', 'PATTERN = re.compile(r"\\\\d+\\s*")'),
        # Another indentation and line break.
        (
            "def total(items):\n  return sum(item.count  for item in items)",
            "def total(items):\n    return sum(item.count for item in items)",
        ),
        # A word that is not there.
        ("    return sum(i.count for i in items)", "    return sum(item.count for"),
    ],
)
def test_a_text_that_is_not_there_is_answered_with_the_place_it_means(old, shown):
    # The fault: the model guesses again and again how the file writes it.
    assert shown in instead_of(FILE, old)


def test_an_edit_that_is_done_already_says_so():
    said = instead_of(FILE, "def average(items):", "def mean(items):")
    assert "already" in said and "line 8" in said


def test_a_text_like_nothing_in_the_file_shows_none_of_it():
    assert "def " not in instead_of(FILE, "<html><body>")
    assert instead_of("", "anything")
