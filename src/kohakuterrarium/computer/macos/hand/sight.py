"""What a window is, and how the desk sees it."""

from dataclasses import dataclass

WINDOW, DIALOG, OTHER, UNKNOWN = "window", "dialog", "other", ""
# A dialog that hangs on its window and has no frame of its own.
SHEET = "sheet"
# What lies on a desk where no window is.
BACKGROUND = (38, 36, 34)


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
