"""The parts of a look that somebody makes, and how large its files may be."""

# What each picture is for; the first two have to be there.
NEEDED = ("still", "work")
PARTS = (*NEEDED, "wait", "idle", "sleep", "face")
# The name of its file, without the ending, and what is understood too.
FILE_NAMES = {
    "still": ("still",),
    "work": ("working", "work"),
    "wait": ("waiting", "wait"),
    "idle": ("idle",),
    "sleep": ("sleeping", "sleep"),
    "face": ("face",),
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


def shown() -> dict[str, int]:
    """The limits a client tells the user."""
    return {
        "picture_bytes": PICTURE_BYTES,
        "package_bytes": PACKAGE_BYTES,
        "side": SIDE,
        "frames": FRAMES,
        "name_chars": NAME_CHARS,
    }


__all__ = [
    "DRAFT",
    "FILE_NAMES",
    "FRAMES",
    "NAME_CHARS",
    "NEEDED",
    "PACKAGE_BYTES",
    "PACKAGE_FILES",
    "PARTS",
    "PICTURE_BYTES",
    "PIXELS",
    "SIDE",
    "shown",
]
