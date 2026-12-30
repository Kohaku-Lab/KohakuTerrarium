"""What a window is, and how the desk sees it."""

import math
from dataclasses import dataclass

Box = tuple[int, int, int, int]

WINDOW, DIALOG, OTHER, UNKNOWN = "window", "dialog", "other", ""
# A dialog that hangs on its window and has no frame of its own.
SHEET = "sheet"
# What lies on a desk where no window is.
BACKGROUND = (38, 36, 34)
# The box of a window that has no place: it is there, but nobody can see or press it.
NOWHERE: Box = (0, 0, 0, 0)
# No monitor reaches this far; macOS names a rectangle without bounds with larger numbers.
_FARTHEST = 1_000_000


def box_of(left: float, top: float, width: float, height: float) -> Box | None:
    """A rectangle of macOS in whole points; ``None`` for one that is no place, such as
    ``CGRectNull``."""
    parts = left, top, width, height
    if not all(math.isfinite(part) and abs(part) <= _FARTHEST for part in parts):
        return None
    return tuple(round(part) for part in parts)


def has_place(box: Box) -> bool:
    """Whether there is anything of it to see or to press."""
    return min(box[2:]) > 0


@dataclass(frozen=True)
class DeskWindow:
    """A window on the desk; the box is in points of the desk.

    ``main`` is the window a dialog or a menu belongs to, else the window itself.
    ``scale`` is how much smaller it is there than on the monitor. ``users`` marks a
    window the creature uses for the user, beside those of its own programs.
    """

    id: int
    process: int
    title: str
    x: int
    y: int
    width: int
    height: int
    main: int = 0
    kind: str = WINDOW
    users: bool = False
    scale: float = 1.0

    def holds(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def inside(self, x: float, y: float) -> tuple[float, float]:
        """A point of the desk, in points of the window as it really is."""
        return (x - self.x) / self.scale, (y - self.y) / self.scale
