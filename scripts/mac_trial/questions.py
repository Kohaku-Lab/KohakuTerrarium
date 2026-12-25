"""The questions of macOS that lie in front of everything, answered with no."""

from kohakuterrarium.computer.macos.hand.system import windows
from kohakuterrarium.computer.macos.hand.system.access import Element

ASKS = "UserNotificationCenter"
NO = ("Don’t Allow", "Don't Allow")


def answer_all() -> list[str]:
    """What was asked."""
    asked = []
    for process in {w.process for w in windows.on_screen() if w.owner == ASKS}:
        for window in Element.of(process).children("AXWindows"):
            parts = [window, *window.children("AXChildren")]
            asked += [part.get("AXValue") for part in parts if part.get("AXValue")]
            for part in parts:
                if part.get("AXTitle") in NO:
                    part.press()
    return asked


def titles_of(owner: str) -> list[str]:
    """The titles of the windows of a program, the front one first."""
    there = [w for w in windows.on_screen() if w.owner == owner and w.title]
    return [w.title for w in there if w.layer == 0]
