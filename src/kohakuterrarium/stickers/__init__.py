"""Stickers: pictures that stand for a mood, sent by the user and by Gems.

In a message a sticker is its words, ``[sticker: Kohaku says hi]``; the picture is only
for people. See ``README.md``.
"""

from kohakuterrarium.stickers.marks import has_mark, take_out, without_marks
from kohakuterrarium.stickers.pack import PICTURES, Pack, Sticker, token
from kohakuterrarium.stickers.shelf import Shelf, shelf

__all__ = [
    "PICTURES",
    "Pack",
    "Shelf",
    "Sticker",
    "has_mark",
    "shelf",
    "take_out",
    "token",
    "without_marks",
]
