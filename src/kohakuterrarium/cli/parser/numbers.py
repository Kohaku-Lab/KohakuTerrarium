"""The kinds of numbers that options take; any other text is a mistake of who typed it."""

import argparse
import math

from kohakuterrarium.cli.words import say

_FROM_0 = "{text} is not a number of seconds from 0 up"


def seconds(text: str) -> float:
    """A number of seconds from 0 up, ``inf`` included."""
    number = float(text)
    if not number >= 0:
        raise argparse.ArgumentTypeError(say(_FROM_0, text=text))
    return number


def finite_seconds(text: str) -> float:
    """A number of seconds from 0 up that has an end."""
    if math.isinf(number := seconds(text)):
        raise argparse.ArgumentTypeError(say(_FROM_0, text=text))
    return number


def time_limit(text: str) -> float | None:
    """A number of seconds from 0 up; ``inf`` is None, no limit."""
    number = seconds(text)
    return None if math.isinf(number) else number


def pause(text: str) -> float:
    """The seconds between two of many: more than 0, and an end."""
    number = float(text)
    if not 0 < number < math.inf:
        wrong = "{text} is not a number of seconds above 0"
        raise argparse.ArgumentTypeError(say(wrong, text=text))
    return number


def from_one(text: str) -> int:
    """A whole number from 1 up."""
    if (number := int(text)) < 1:
        wrong = "{text} is not a whole number from 1 up"
        raise argparse.ArgumentTypeError(say(wrong, text=text))
    return number


__all__ = ["finite_seconds", "from_one", "pause", "seconds", "time_limit"]
