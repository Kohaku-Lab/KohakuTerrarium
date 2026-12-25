"""The output of a program as plain text."""

import re

# colours, cursor moves, titles and links
ESCAPES = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_=>])"
)
# one that the end of the text cuts
OPEN_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|\][^\x07\x1b]*\x1b?)?$")


class Plain:
    """Terminal output as text, in pieces: an escape sequence may span two of them."""

    def __init__(self) -> None:
        self._held = ""

    def __call__(self, text: str) -> str:
        text = ESCAPES.sub("", self._held + text).replace("\r\n", "\n")
        cut = OPEN_ESCAPE.search(text)
        end = cut.start() if cut else len(text) - text.endswith("\r")
        self._held = text[end:]
        return text[:end]
