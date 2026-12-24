"""Estimate what a text costs a model."""

# Conservative chars-per-token for prompt-size estimation: slightly low for
# English/code, which over-estimates tokens and errs toward eliding when a
# rebuilt conversation is close to the threshold.
CHARS_PER_TOKEN = 3.5


def text_weight(text: str) -> int:
    """UTF-8 length: a CJK character costs about one token, not a fraction of one."""
    return len(text) if text.isascii() else len(text.encode("utf-8", "surrogatepass"))


# Tokens per character by kind, fitted to the answers of real sessions: within a fifth
# of the count of GPT and Claude tokenizers, where bytes alone are off by half.
_LETTER, _DIGIT, _SPACE, _LINE, _SYMBOL = 0.23, 0.9, 0.05, 0.7, 0.55
_NARROW, _WIDE = 0.5, 0.95
_DIGITS, _LINES = b"0123456789", b"\n\r\t"
_SYMBOLS = bytes(c for c in range(33, 127) if not chr(c).isalnum())
_FOLLOWING, _WIDE_FIRST = bytes(range(0x80, 0xC0)), bytes(range(0xE0, 0x100))
_NARROW_FIRST = bytes(range(0xC0, 0xE0))


def closer_tokens(text: str) -> float:
    """The tokens of one text from the kinds of its characters, neither high nor low."""
    raw = text.encode("utf-8", "replace")

    def many(kind: bytes) -> int:
        return len(raw) - len(raw.translate(None, kind))

    digits, lines, symbols = many(_DIGITS), many(_LINES), many(_SYMBOLS)
    spaces = raw.count(b" ")
    wide = narrow = following = 0
    if not text.isascii():
        wide, narrow = many(_WIDE_FIRST), many(_NARROW_FIRST)
        following = many(_FOLLOWING)
    letters = len(raw) - digits - lines - symbols - spaces - wide - narrow - following
    return (
        letters * _LETTER
        + digits * _DIGIT
        + spaces * _SPACE
        + lines * _LINE
        + symbols * _SYMBOL
        + narrow * _NARROW
        + wide * _WIDE
    )


def text_tokens(text: str) -> int:
    """Conservatively estimate the tokens of one text."""
    return int(text_weight(text) / CHARS_PER_TOKEN)
