"""Whether a condition of a step holds on a screen now."""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from kohakuterrarium.computer.pictures import opened, part_different, share_different
from kohakuterrarium.computer.places.protocol import Region, Screen
from kohakuterrarium.computer.steps.reading import in_reading_order

CHANGED_FROM = 0.002
STILL_BELOW = 0.0008
ASK_EVERY_S = 0.15
SHOWN_TEXT = 300
# What cannot be read must stay so for this long, as a reading may miss it once.
STILL_GONE_S = 0.3
# The same at the end of a repeat, where a button is often hidden while it works.
ENDED_S = 1.5
# Stands for a line that cannot be read, so that no text is found across it.
_GAP = "\0"


class Judge:
    """Answers conditions; ``remember`` keeps the picture that ``changed`` compares with."""

    def __init__(self, screen: Screen) -> None:
        self._screen = screen
        self._before: bytes | None = None

    async def remember(self) -> None:
        self._before = await self._screen.picture(pointer=False)

    async def wait_for(
        self,
        condition: dict[str, Any],
        seconds: float,
        gate: Callable[[], None] = lambda: None,
    ) -> tuple[bool, str]:
        """Ask until the condition holds or the time is over; also says what was seen.

        ``gate`` is called before each question and may raise to end the wait.
        """
        until = time.monotonic() + seconds
        while True:
            gate()
            holds, seen = await self.holds(condition)
            if holds or time.monotonic() >= until:
                return holds, seen
            await asyncio.sleep(ASK_EVERY_S)

    async def ends(self, condition: dict[str, Any]) -> tuple[bool, str]:
        """Whether a repeat has reached its condition; what is gone is watched longer."""
        return await self.holds(condition, ENDED_S)

    async def holds(
        self, condition: dict[str, Any], gone_for: float = STILL_GONE_S
    ) -> tuple[bool, str]:
        region: Region | None = condition.get("region")
        if "window" in condition or "window_gone" in condition:
            titles = [window.title for window in await self._screen.windows()]
            wanted = condition.get("window", condition.get("window_gone", ""))
            there = any(wanted.lower() in title.lower() for title in titles)
            seen = "open windows: " + ("; ".join(titles) or "none")
            return there == ("window" in condition), seen
        if "text" in condition:
            return await self._reads(condition["text"], region)
        if "text_gone" in condition:
            until = time.monotonic() + gone_for
            while True:
                last = time.monotonic() >= until
                there, seen = await self._reads(condition["text_gone"], region)
                if there or last:
                    return not there, seen
                await asyncio.sleep(ASK_EVERY_S)
        if "file" in condition:
            path, inside = condition["file"], condition.get("inside", "")
            if await self._screen.exists(path, inside):
                return True, ""
            if inside and await self._screen.exists(path):
                return False, f"{path} does not have {inside!r} in it"
            return False, f"{path} does not exist"
        if "still" in condition:
            return await self._stands(condition["still"], region)
        if self._before is None:
            await self.remember()
        share = await self._difference(self._before, region, region)
        seen = f"{share:.2%} of the picture differs from before"
        return (share > CHANGED_FROM) == condition["changed"], seen

    async def _reads(self, wanted: str, region: Region | None) -> tuple[bool, str]:
        """Whether the text stands there, in the order of the place or row by row."""
        words = await self._screen.words(region)
        rows = in_reading_order(words)
        there = any(
            _plain(wanted) in _plain(" ".join(line.text or _GAP for line in lines))
            for lines in (words, rows)
        )
        read = " ".join(line.shown for line in rows)
        return there, f"text read: {read[:SHOWN_TEXT] or 'none'}"

    async def _stands(self, ms: float, region: Region | None) -> tuple[bool, str]:
        """Whether nothing moves for ``ms``, and else how much does and where."""
        first = await self._screen.picture(region, pointer=False)
        await asyncio.sleep(ms / 1000)
        now = await self._screen.picture(region, pointer=False)
        share = await asyncio.to_thread(_compared, first, None, now)
        seen = f"{share:.2%} of the picture still moves"
        if share < STILL_BELOW:
            return True, seen
        if part := await asyncio.to_thread(part_different, first, now):
            left, top = region[:2] if region else (0, 0)
            seen += f", in [{left + part[0]}, {top + part[1]}, {part[2]}, {part[3]}]"
        return False, seen

    async def _difference(
        self, before: bytes, crop: Region | None, region: Region | None
    ) -> float:
        """How far the screen is from ``before``, of which only ``crop`` counts."""
        now = await self._screen.picture(region, pointer=False)
        return await asyncio.to_thread(_compared, before, crop, now)


def _compared(before: bytes, crop: Region | None, now: bytes) -> float:
    old = opened(before)
    if crop:
        x, y, width, height = crop
        old = old.crop((x, y, x + width, y + height))
    return share_different(old, opened(now))


def _plain(text: str) -> str:
    return " ".join(text.lower().split())
