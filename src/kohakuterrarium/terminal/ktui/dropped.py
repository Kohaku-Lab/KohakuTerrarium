"""The path of an image that a terminal writes when a file is dropped on it, or that is pasted."""

import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.media_types import media_type
from kohakuterrarium.utils.wording.common_start import common_start

logger = get_logger(__name__)

# the shortest text that can be such a path
LEAST = 6
LONGEST = 4096
# a quoted path, or one without a space that is not escaped
_QUOTED = r"'([^']+)'|\"([^\"]+)\""
_WORDS = re.compile(rf"{_QUOTED}|((?:\\.|[^\s\\])+)")
_WINDOWS_WORDS = re.compile(rf"{_QUOTED}|(\S+)")


def dropped_images(before: str, text: str) -> tuple[list[Path], str]:
    """The images whose paths came into ``before`` in one piece, and ``text`` without them.

    Nothing else may stand in that piece, and every one of them has to be there.
    """
    start = len(common_start((before, text)))
    behind = min(len(before), len(text)) - start
    same = common_start((before[::-1], text[::-1]))[:behind]
    end = len(text) - len(same)
    piece = text[start:end].strip()
    if not LEAST <= len(piece) <= LONGEST:
        return [], text
    images = _image(piece)
    paths = [images] if images else [_image(word) for word in _words(piece)]
    if not paths or None in paths:
        return [], text
    left, right = text[:start], text[end:]
    return paths, left + right if right else left.rstrip(" ")


def _words(piece: str) -> list[str]:
    """What a shell would read as the words of ``piece``."""
    windows = os.name == "nt"
    found = (_WINDOWS_WORDS if windows else _WORDS).finditer(piece)
    return [
        m[1] or m[2] or (m[3] if windows else re.sub(r"\\(.)", r"\1", m[3]))
        for m in found
    ]


def _image(word: str) -> Path | None:
    """The image a whole path names."""
    if word.startswith("file://"):
        parts = urlsplit(word)
        word = url2pathname(unquote(parts.path)) if not parts.netloc else ""
    if not media_type(Path(word)).startswith("image/"):
        return None
    try:
        path = Path(word).expanduser()
        return path if path.is_absolute() and path.is_file() else None
    except (OSError, RuntimeError, ValueError) as error:
        logger.debug("Not a path", error=str(error))
        return None
