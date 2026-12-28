"""What is wrong with the pictures of a look, in words that a client can also say itself."""

from typing import Any

from kohakuterrarium.looks.made.limits import (
    ACTS,
    FRAMES,
    PACKAGE_BYTES,
    PACKAGE_FILES,
    PICTURE_BYTES,
    SIDE,
)

_MEGA = 1024 * 1024
# By code: the sentence, and the numbers in it.
FAULTS: dict[str, tuple[str, dict[str, int]]] = {
    "zip_broken": ("This zip file cannot be read.", {}),
    "zip_locked": ("This zip file has a password. Make one without.", {}),
    "zip_files": (
        "This zip file holds too many files (more than {most}).",
        {"most": PACKAGE_FILES},
    ),
    "zip_heavy": (
        "This zip file is larger than {most} MB.",
        {"most": PACKAGE_BYTES // _MEGA},
    ),
    "live2d": ("This is a Live2D model. KT cannot show those yet.", {}),
    "nothing_known": ("There is no PNG, WebP or GIF picture in this zip file.", {}),
    "heavy": (
        "This picture is larger than {most} MB.",
        {"most": PICTURE_BYTES // _MEGA},
    ),
    "no_webp": (
        "KT on a phone cannot read WebP. Save the picture as PNG, APNG or GIF.",
        {},
    ),
    "not_picture": ("This is not a PNG, WebP or GIF picture.", {}),
    "broken": ("This picture is damaged and cannot be read to its end.", {}),
    "wide": (
        "This picture is more than {most} pixels wide or high.",
        {"most": SIDE},
    ),
    "long": ("This picture has more than {most} frames.", {"most": FRAMES}),
    "too_much": (
        "This picture is too large for its many frames. Make it smaller or shorter.",
        {},
    ),
    "acts": ("A look has at most {most} acts.", {"most": ACTS}),
    "empty": ("There is nothing to see in this picture.", {}),
}


class LookFault(Exception):
    """One fault of a picture or a package, by its code in ``FAULTS``."""

    def __init__(self, code: str) -> None:
        text, numbers = FAULTS[code]
        super().__init__(text.format(**numbers))
        self.code = code
        self.numbers = numbers

    def shown(self) -> dict[str, Any]:
        """``code``, the numbers and the sentence in English."""
        return {"code": self.code, **self.numbers, "text": str(self)}


__all__ = ["FAULTS", "LookFault"]
