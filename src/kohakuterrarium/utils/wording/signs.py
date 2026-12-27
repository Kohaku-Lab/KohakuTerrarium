"""Signs that nobody sees, such as one that turns the rest of a line around, made visible.

The web page has the same in ``design/format/signs.js``; the cases of both are in
``tests/fixtures/hidden_signs.json``.
"""

import unicodedata

# Control, format, surrogate, line- and paragraph-separator characters.
_HIDDEN = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
# Inside emoji and many scripts these belong to the text.
_JOINERS = "\u200c\u200d"


def signs_shown(text: str, joiners: bool = False) -> str:
    """``text``, such as a path or a command, for the eye alone: each hidden sign as
    ``[U+202E]``.

    With ``joiners`` those within emoji and words too, for what a user approves.
    """
    if text.isprintable():
        return text
    kept = "\n\t" if joiners else "\n\t" + _JOINERS
    return "".join(
        (
            char
            if char in kept or unicodedata.category(char) not in _HIDDEN
            else f"[U+{ord(char):04X}]"
        )
        for char in text.replace("\r\n", "\n")
    )


__all__ = ["signs_shown"]
