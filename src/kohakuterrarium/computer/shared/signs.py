"""How a line parts into pieces that can be looked for: words, and single signs of
the scripts that put no spaces between words."""

import re

# Punctuation of these scripts and full-width punctuation, without letters and digits.
MARKS = "\u3001\u3002\u3008-\u3011\u3014-\u301f\uff01-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65"
# Kana, Chinese characters and MARKS.
SPACELESS = "\u3005-\u3007\u3041-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff" + MARKS
_PIECES = re.compile(f"[{SPACELESS}]|[^\\s{SPACELESS}]+")


_MARK = re.compile(f"[{MARKS}]")


def is_mark(piece: str) -> bool:
    """Whether a piece is one of the marks between or around words."""
    return bool(_MARK.fullmatch(piece))


def pieces(text: str) -> list[str]:
    return _PIECES.findall(text)
