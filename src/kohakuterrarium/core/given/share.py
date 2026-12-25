"""What the files and the pictures that come together may take of a small context.

What comes together stands between two answers of the model. Only what stands there
decides, so that a model gets the same in every later request.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import ceil
from typing import Any

from kohakuterrarium.core.conversation.text_size import closer_tokens
from kohakuterrarium.core.given.long_text import ends
from kohakuterrarium.core.incoming.pointing import is_pointing
from kohakuterrarium.llm.message import FilePart, ImagePart, Message
from kohakuterrarium.llm.room import PICTURE_TOKENS, Room

# The least a text of a file is cut to.
_LEAST_TOKENS = 200
# Sizes are estimated: a file that is larger by less than this stays whole.
_SPARE = 1.25


@dataclass(frozen=True)
class Share:
    """What one message may bring: tokens for each file and a number of pictures.

    Without a number there is no limit.
    """

    tokens: int = 0
    pictures: int | None = None


def files_of(message: Message) -> list[FilePart]:
    """The files of a message, without what only points at something."""
    parts = message.content if isinstance(message.content, list) else ()
    return [one for one in parts if isinstance(one, FilePart) and not is_pointing(one)]


def pictures_of(message: Message) -> list[tuple[int, ImagePart]]:
    """The pictures of a message with their places in its content."""
    parts = message.content if isinstance(message.content, list) else ()
    return [(at, one) for at, one in enumerate(parts) if isinstance(one, ImagePart)]


def shares_of(messages: Sequence[Message], room: Room, sees: bool) -> list[Share]:
    """The share of each of ``messages`` for a model with ``room``, which ``sees``
    pictures or does not."""
    shares = [Share()] * len(messages)
    if not room.small:
        return shares
    begun = 0
    for at in range(len(messages) + 1):
        if at == len(messages) or messages[at].role in ("assistant", "system"):
            shares[begun:at] = _shared(messages[begun:at], room, sees)
            begun = at + 1
    return shares


def split(left: int, files: int, pictures: int) -> tuple[int, int]:
    """Of ``left`` tokens the part of each of ``files``, and how many ``pictures`` fit."""
    of_pictures = left // 2 if files else left
    shown = min(pictures, max(1, of_pictures // PICTURE_TOKENS))
    of_files = max(left // 2, left - shown * PICTURE_TOKENS)
    return max(1, of_files // max(1, files)), shown


def left_beside(room: Room, words: int) -> int:
    """The tokens of a small ``room`` for the files and pictures beside ``words``."""
    # In steps, so that a word more or less in a result changes nothing.
    step = room.tokens // 16
    return max(room.attached, room.results - ceil(words / step) * step)


def _shared(messages: Sequence[Message], room: Room, sees: bool) -> list[Share]:
    files = sum(len(files_of(one)) for one in messages)
    pictures = [len(pictures_of(one)) if sees else 0 for one in messages]
    if not files and not any(pictures):
        return [Share()] * len(messages)
    words = sum(closer_tokens(one.get_text_content()) for one in messages)
    of_file, shown = split(left_beside(room, words), files, sum(pictures))
    shares = []
    for count in pictures:
        taken = min(count, shown)
        shares.append(Share(of_file, taken if sees else None))
        shown -= taken
    return shares


def cut_parts(
    parts: list[dict[str, Any]], tokens: int, sees: bool, keep: Callable[[str], str]
) -> list[dict[str, Any]]:
    """What a model gets of the texts and pictures of a file within ``tokens`` (blocking).

    ``parts`` themselves when they fit. ``keep`` writes a text into a file and returns
    its path.
    """
    texts = [one for one in parts if one["type"] == "text"]
    pictures = sum(one["type"] == "image_url" for one in parts) if sees else 0
    size = sum(closer_tokens(one["text"]) for one in texts)
    if size + pictures * PICTURE_TOKENS <= tokens * _SPARE:
        return parts
    shown = tokens // (2 if texts else 1) // PICTURE_TOKENS
    shown = min(pictures, max(1, shown))
    is_left_out = pictures > shown
    left = max(_LEAST_TOKENS, tokens - shown * PICTURE_TOKENS)
    share = max(_LEAST_TOKENS, left // max(1, len(texts)))
    cut, seen = [], 0
    for one in parts:
        seen += one["type"] == "image_url"
        if one["type"] == "text" and closer_tokens(one["text"]) > share:
            cut.append({**one, "text": ends(one["text"], share, keep, "file")})
        elif one["type"] != "image_url" or not is_left_out or seen <= shown:
            cut.append(one)
    if is_left_out:
        said = (
            f"[{pictures - shown} more pictures of this file are left out here, because "
            "your context has no room for them. The read tool shows a part of it.]"
        )
        cut.append({"type": "text", "text": said})
    return cut


__all__ = [
    "Share",
    "cut_parts",
    "files_of",
    "left_beside",
    "pictures_of",
    "shares_of",
    "split",
]
