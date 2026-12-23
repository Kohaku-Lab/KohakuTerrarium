"""One finger and the keys of a phone: what is pressed now, and how to press."""

import asyncio
from collections.abc import Iterable

from kohakuterrarium.computer.android.hand import messages
from kohakuterrarium.computer.android.hand.control import Control
from kohakuterrarium.computer.android.hand.keys import key_code, modifier
from kohakuterrarium.computer.errors import ScreenError

Point = tuple[float, float]

TAP_MS = 60.0
LONG_MS = 700.0
BETWEEN_TAPS_S = 0.09
KEY_GAP_S = 0.012
STEP_MS = 10.0
# A finger that rests before it leaves does not throw a list on.
REST_S = 0.06


class Fingers:
    """Moves the finger and presses keys; remembers both, so that all can be let go."""

    def __init__(self, control: Control) -> None:
        self._control = control
        self.size = (1, 1)
        self.at: Point = (0.0, 0.0)
        self._touching = False
        self._held: dict[str, int] = {}

    @property
    def holding(self) -> bool:
        return self._touching or bool(self._held)

    async def down(self, point: Point) -> None:
        self.at, self._touching = point, True
        await self._touch(messages.DOWN)

    async def move(self, point: Point) -> None:
        """Move the finger if it touches; else only remember where it is."""
        self.at = point
        if self._touching:
            await self._touch(messages.MOVE)

    async def up(self, point: Point | None = None) -> None:
        self.at = point or self.at
        if self._touching:
            self._touching = False
            await self._touch(messages.UP)

    async def tap(self, point: Point, count: int, ms: float) -> None:
        for number in range(count):
            if number:
                await asyncio.sleep(BETWEEN_TAPS_S)
            await self.down(point)
            await asyncio.sleep(ms / 1000)
            await self.up()

    async def glide(self, path: list[Point], ms: float) -> None:
        """Move through every point of ``path`` at one speed, ``ms`` in all."""
        legs = list(zip(path, path[1:]))
        lengths = [
            max(1e-6, ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5) for a, b in legs
        ]
        whole = sum(lengths) or 1.0
        clock = asyncio.get_running_loop().time
        started, passed = clock(), 0.0
        for (a, b), length in zip(legs, lengths):
            count = max(2, int(ms * length / whole / STEP_MS))
            for step in range(1, count + 1):
                part = step / count
                await self.move(
                    (a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part)
                )
                due = started + ms / 1000 * (passed + length * part) / whole
                await asyncio.sleep(max(0.0, due - clock()))
            passed += length

    async def drag(self, path: list[Point], ms: float) -> None:
        await self.down(path[0])
        await self.glide(path, ms)
        await asyncio.sleep(REST_S)
        await self.up()

    async def scroll(self, dx: int, dy: int) -> None:
        await self._control.send(messages.scroll(*self.at, dx, dy, self.size))

    async def keys_down(self, names: Iterable[str]) -> None:
        for name in names:
            self._held[name] = _code(name)
            await self._key(messages.DOWN, self._held[name])
            await asyncio.sleep(KEY_GAP_S)

    async def keys_up(self, names: Iterable[str]) -> None:
        for name in reversed(list(names)):
            code = self._held.pop(name, None) or _code(name)
            await self._key(messages.UP, code)
            await asyncio.sleep(KEY_GAP_S)

    async def write(self, text: str, gap_ms: float) -> bool:
        """Write ``text``; tells whether a part no keyboard has was pasted."""
        pasted = False
        lines = text.replace("\r\n", "\n").split("\n")
        for number, line in enumerate(lines):
            if number:
                await self._key(messages.DOWN, _code("enter"))
                await self._key(messages.UP, _code("enter"))
            if not line:
                continue
            if not (line.isascii() and line.isprintable()):
                await self._control.paste(line)
                pasted = True
                continue
            size = 1 if gap_ms else messages.TEXT_BYTES
            for start in range(0, len(line), size):
                await self._control.send(messages.text(line[start : start + size]))
                await asyncio.sleep(gap_ms / 1000)
        return pasted

    async def let_go(self) -> None:
        """Lift the finger and release every key that is still held."""
        await self.up()
        await self.keys_up(list(self._held))

    async def _touch(self, action: int) -> None:
        await self._control.send(messages.touch(action, *self.at, self.size))

    async def _key(self, action: int, code: int) -> None:
        modifiers = 0
        for name in self._held:
            modifiers |= modifier(name)
        await self._control.send(messages.key(action, code, modifiers))


def _code(name: str) -> int:
    code = key_code(name)
    if code is None:
        raise ScreenError(f"there is no key {name!r}")
    return code
