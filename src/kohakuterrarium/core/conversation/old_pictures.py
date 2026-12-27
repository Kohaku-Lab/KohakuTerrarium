"""Leave old pictures of a screen out of a model request.

Every request holds the whole conversation again, and a screen that was seen many
answers ago says nothing about the one of now. The saved conversation keeps them all.
"""

from typing import Any

# What an ``ImagePart`` of a screen has as its source, and how the name of one
# begins that shows the whole screen.
SCREEN_SOURCE = "computer"
WHOLE_SCREEN = "screen "
# Answers with pictures whose pictures always stay.
LOOKS_KEPT = 5
# Pictures leave in blocks of this size, as the provider's cache is lost behind the first.
BLOCK = 30
LEFT_OUT = "[older picture of the screen, left out]"


def without_old_pictures(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``messages`` with a sentence in place of each old picture of a screen.

    What leaves depends only on ``messages``, so two requests of one conversation
    begin alike until the next block is full.
    """
    looks: list[tuple[int, int, int]] = []
    answers = newest_whole = 0
    for at, message in enumerate(messages):
        answers += message.get("role") == "assistant"
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for n, part in enumerate(content):
            if (name := _screen_name(part)) is None:
                continue
            if name.startswith(WHOLE_SCREEN):
                newest_whole = len(looks)
            looks.append((answers, at, n))
    seen = sorted({answer for answer, _, _ in looks})
    if len(seen) <= LOOKS_KEPT:
        return messages
    old = sum(answer < seen[-LOOKS_KEPT] for answer, _, _ in looks)
    # later pictures may show only what differs from the newest whole one
    leaving = min(old, newest_whole) // BLOCK * BLOCK
    result = list(messages)
    for _, at, n in looks[:leaving]:
        content = list(result[at]["content"])
        content[n] = {"type": "text", "text": LEFT_OUT}
        result[at] = {**result[at], "content": content}
    return result


def _screen_name(part: dict[str, Any]) -> str | None:
    """What a picture of a screen is called; ``None`` for any other part."""
    meta = part.get("meta") or {}
    if part.get("type") != "image_url" or meta.get("source_type") != SCREEN_SOURCE:
        return None
    return meta.get("source_name") or ""


__all__ = ["LEFT_OUT", "SCREEN_SOURCE", "WHOLE_SCREEN", "without_old_pictures"]
