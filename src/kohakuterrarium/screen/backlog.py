"""What the user did on a screen that the screen has not done yet."""

import asyncio
from typing import Any

# Turns of the wheel closer together than this, in pixels, mean the same list.
NEAR = 40


class Backlog:
    """The messages of a panel in their order.

    A screen may take longer for a turn of the wheel than the user does. Those that
    wait become one, and of a pointer that only passes over the last place counts.
    """

    def __init__(self) -> None:
        self._waiting: list[dict[str, Any]] = []
        self._there = asyncio.Event()
        self._pressed = False

    def add(self, message: dict[str, Any]) -> None:
        step = _step(message)
        match step.get("do"):
            case "down" | "up":
                self._pressed = step["do"] == "down"
            case "scroll" if not self._pressed:
                self._drop_move()
                if (last := self._last("scroll")) and _near(last, step):
                    more = {
                        side: _turns(last, side) + _turns(step, side) for side in _WAYS
                    }
                    self._waiting.pop()
                    message = {**message, "step": {**step, **more}}
            case "move" if not self._pressed:
                self._drop_move()
        self._waiting.append(message)
        self._there.set()

    async def next(self) -> dict[str, Any]:
        while not self._waiting:
            self._there.clear()
            await self._there.wait()
        return self._waiting.pop(0)

    def _drop_move(self) -> None:
        if self._last("move"):
            self._waiting.pop()

    def _last(self, kind: str) -> dict[str, Any] | None:
        step = _step(self._waiting[-1]) if self._waiting else {}
        return step if step.get("do") == kind else None


_WAYS = ("dx", "dy")


def _step(message: dict[str, Any]) -> dict[str, Any]:
    step = message.get("step") if message.get("type") == "input" else None
    return step if isinstance(step, dict) else {}


def _turns(step: dict[str, Any], side: str) -> float:
    return _number(step.get(side)) or 0


def _near(one: dict[str, Any], other: dict[str, Any]) -> bool:
    points = [[_number(step.get(side)) for side in ("x", "y")] for step in (one, other)]
    if None in (*points[0], *points[1]) or one.get("with") != other.get("with"):
        return False
    return max(abs(a - b) for a, b in zip(*points)) <= NEAR


def _number(value: Any) -> float | None:
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    return value if is_number else None
