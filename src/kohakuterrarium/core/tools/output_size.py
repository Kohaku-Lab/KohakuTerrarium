"""How much text fits into the answer of a tool.

A limit that a config states counts bytes. The default one also counts tokens, because
Chinese, numbers and symbols have more of them in the same bytes than English has.
"""

from math import ceil

from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.modules.tool.base import (
    DEFAULT_MAX_OUTPUT,
    OUTPUT_TOKENS,
    DefaultMaxOutput,
)


def output_size(text: str, limit: int) -> int:
    """The size of ``text`` as ``limit`` counts it."""
    size = len(text) if text.isascii() else len(text.encode("utf-8", "replace"))
    if not isinstance(limit, DefaultMaxOutput):
        return size
    return max(size, ceil(closer_tokens(text) * DEFAULT_MAX_OUTPUT / OUTPUT_TOKENS))


def beginning(text: str, room: int, limit: int) -> str:
    """The beginning of ``text`` that takes at most ``room`` of ``limit``."""
    while text and (size := output_size(text, limit)) > room:
        text = text[: min(len(text) - 1, len(text) * room // size)]
    return text


def ending(text: str, room: int, limit: int) -> str:
    """The end of ``text`` that takes at most ``room`` of ``limit``."""
    while text and (size := output_size(text, limit)) > room:
        text = text[max(1, len(text) - len(text) * room // size) :]
    return text


__all__ = ["beginning", "ending", "output_size"]
