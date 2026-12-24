"""The pictures of an answer: whole, or only what is new since the last whole one."""

import asyncio
import base64
from dataclasses import dataclass
from typing import TYPE_CHECKING

from kohakuterrarium.computer.pictures import (
    cut_out,
    enlarged,
    fitted,
    part_different,
)
from kohakuterrarium.computer.places.protocol import Region
from kohakuterrarium.core.conversation.old_pictures import (
    SCREEN_SOURCE,
    WHOLE_SCREEN,
)
from kohakuterrarium.llm.message import ContentPart, ImagePart, TextPart

if TYPE_CHECKING:
    from kohakuterrarium.computer.session import ComputerSession

# Services take about 32 MB for a request, which holds every earlier picture again, in a
# third more bytes. Above that, pictures or the whole conversation get lost.
PICTURE_BYTES = 200_000
ENLARGED_SIDE = 1280
# How much of the screen may differ for only that part to be shown.
PART_SHARE = 1 / 6
NOW = "now"
PART_OF = "part of the screen "
SAME = "{when} looks the same as in your last whole picture."
PART = (
    "{when} looks as in your last whole picture except in "
    "[{0}, {1}, {2}, {3}]; that part, not enlarged:"
)


@dataclass(frozen=True)
class Reader:
    """Whom an answer is for: whether pictures reach it, and whether the pictures of
    earlier answers are still before it."""

    sees: bool
    remembers: bool = False


async def shown(
    session: "ComputerSession",
    reader: Reader,
    name: str,
    png: bytes,
    region: Region | None,
) -> list[ContentPart]:
    """One picture with the words that belong to it.

    ``name`` is the step that asked for it, or ``NOW`` for the one after the steps.
    """
    when = "The screen" if name == NOW else f"The screen at step {name}"
    if region is not None:
        heading = [] if name == NOW else [f"Picture of step {name}, {list(region)}:"]
        png = await asyncio.to_thread(enlarged, png, ENLARGED_SIDE)
        return _with(heading, await _image(png, PART_OF + name))
    part = None
    if reader.remembers and session.whole is not None:
        part = await asyncio.to_thread(part_different, session.whole, png)
    if part is not None and part[2] == 0:
        return [TextPart(text=SAME.format(when=when))]
    if part is not None and _is_small(part, session):
        cut = await asyncio.to_thread(cut_out, png, part)
        return _with([PART.format(*part, when=when)], await _image(cut, PART_OF + name))
    if reader.remembers:
        session.whole = png
    heading = [] if name == NOW else [f"Picture of step {name}:"]
    return _with(heading, await _image(png, WHOLE_SCREEN + name))


def _is_small(part: Region, session: "ComputerSession") -> bool:
    width, height = session.size or (0, 0)
    return part[2] * part[3] < PART_SHARE * width * height


def _with(heading: list[str], image: ImagePart) -> list[ContentPart]:
    return [*(TextPart(text=line) for line in heading), image]


async def _image(png: bytes, name: str) -> ImagePart:
    data, mime = await asyncio.to_thread(fitted, png, PICTURE_BYTES)
    return ImagePart(
        url=f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}",
        detail="high",
        source_type=SCREEN_SOURCE,
        source_name=name,
    )
