"""The parts of a look that somebody makes, and how large its files may be."""

import re
import unicodedata
from pathlib import PurePosixPath

# What each picture is for; the first has to be there.
NEEDED = ("still",)
PARTS = (*NEEDED, "work", "wait", "idle", "sleep", "face")
# The name of its file, without the ending, and what is understood too.
FILE_NAMES = {
    "still": ("still",),
    "work": ("working", "work"),
    "wait": ("waiting", "wait"),
    "idle": ("idle",),
    "sleep": ("sleeping", "sleep"),
    "face": ("face",),
}

# A picture of any other name is an act of the figure. What a client puts in as one, and
# the ids they get.
ACT = "act"
ACT_ID = re.compile(rf"{ACT}-[1-9]\d?")
ACTS = 60
# The names of acts that fit a moment.
MOODS = {
    "glad": "glad",
    "happy": "glad",
    "done": "glad",
    "sorry": "sorry",
    "sad": "sorry",
    "failed": "sorry",
}

PICTURE_BYTES = 20 * 1024 * 1024
PACKAGE_BYTES = 60 * 1024 * 1024
PACKAGE_FILES = 500
SIDE = 4096
FRAMES = 300
# Of all frames of one picture together.
PIXELS = 400_000_000
NAME_CHARS = 40
# How the id of a look in the making begins.
DRAFT = "draft-"


def plain(name: str) -> str:
    """A name on one line, without signs that nobody sees."""
    seen = (sign for sign in name if unicodedata.category(sign)[0] != "C")
    return " ".join("".join(seen).split())


def title_of(file: str) -> str:
    """What an act is called: the name of its file without the ending."""
    return plain(PurePosixPath(file.replace("\\", "/")).stem)[:NAME_CHARS]


def is_part(name: str) -> bool:
    return name in PARTS or ACT_ID.fullmatch(name) is not None


def shown() -> dict[str, int]:
    """The limits a client tells the user."""
    return {
        "picture_bytes": PICTURE_BYTES,
        "package_bytes": PACKAGE_BYTES,
        "side": SIDE,
        "frames": FRAMES,
        "name_chars": NAME_CHARS,
        "acts": ACTS,
    }


__all__ = [
    "ACT",
    "ACTS",
    "DRAFT",
    "FILE_NAMES",
    "FRAMES",
    "MOODS",
    "NAME_CHARS",
    "NEEDED",
    "PACKAGE_BYTES",
    "PACKAGE_FILES",
    "PARTS",
    "PICTURE_BYTES",
    "PIXELS",
    "SIDE",
    "is_part",
    "plain",
    "shown",
    "title_of",
]
