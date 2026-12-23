"""Estimate what a text costs a model."""

# Conservative chars-per-token for prompt-size estimation: slightly low for
# English/code, which over-estimates tokens and errs toward eliding when a
# rebuilt conversation is close to the threshold.
CHARS_PER_TOKEN = 3.5


def text_weight(text: str) -> int:
    """UTF-8 length: a CJK character costs about one token, not a fraction of one."""
    return len(text) if text.isascii() else len(text.encode("utf-8", "surrogatepass"))


def text_tokens(text: str) -> int:
    """Conservatively estimate the tokens of one text."""
    return int(text_weight(text) / CHARS_PER_TOKEN)
