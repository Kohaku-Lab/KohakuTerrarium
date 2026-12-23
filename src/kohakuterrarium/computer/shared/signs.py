"""How a line parts into pieces that can be looked for: words, and single signs of
the scripts that put no spaces between words."""

import re

# Kana, Chinese characters and their full-width punctuation.
SPACELESS = "\u3005-\u3007\u3041-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_PIECES = re.compile(f"[{SPACELESS}]|[^\\s{SPACELESS}]+")


def pieces(text: str) -> list[str]:
    return _PIECES.findall(text)
