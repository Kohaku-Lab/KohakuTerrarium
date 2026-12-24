"""esc and ctrl+c: what one press does, and the presses that only count when pressed twice."""

from dataclasses import dataclass

from kohakuterrarium.builtins.ktui.keys.state import KeyState
from kohakuterrarium.builtins.ktui.words import say

SECONDS = 2.0
STOP = "stop"
LEAVE = "leave"
# this many ctrl+c in a row leave whatever is open: KohakuTUI ends the process then
CTRL_C_LEAVES = 3


@dataclass
class Arm:
    """A first press waiting for its second: for ``SECONDS``, and only until another key."""

    what: str = ""
    target: str = ""
    until: float = 0.0

    def on(self, what: str, target: str, now: float) -> bool:
        return self.what == what and self.target == target and now < self.until

    def press(self, what: str, target: str, now: float) -> bool:
        """True when this is the second press; the first arms it."""
        second = self.on(what, target, now)
        if second:
            self.clear()
        else:
            self.what, self.target, self.until = what, target, now + SECONDS
        return second

    def clear(self) -> bool:
        """Any other key; True when something was armed."""
        armed = bool(self.what)
        self.what, self.target, self.until = "", "", 0.0
        return armed

    def text(self, now: float) -> str:
        """What the second press would do, while it is waited for."""
        if self.what and now < self.until:
            if self.what == STOP:
                return say("esc again stops {name}", name=self.target)
            return say("ctrl+c again leaves")
        return ""


def escape(state: KeyState, arm: Arm, now: float) -> str:
    """What esc does with no dialog open: ``close`` (the palette), ``unlist`` (what completes
    a word), ``out`` (of an inline
    block), ``back``, ``cancel_edit``, ``clear``, ``arm``, ``stop``, or ``rest`` (nothing to
    undo or stop)."""
    if state.picking:
        action = "close"
    elif state.completing and state.typing:
        action = "unlist"
    elif state.inside:
        action = "out"
    elif state.opened:
        action = "back"
    elif state.editing:
        action = "cancel_edit"
    elif state.draft:
        action = "clear"
    elif state.stops:
        return "stop" if arm.press(STOP, state.stops, now) else "arm"
    else:
        action = "rest"
    arm.clear()
    return action


def ctrl_c(state: KeyState, arm: Arm, now: float, count: int = 1) -> str:
    """What ctrl+c does: ``clear``, ``stop``, ``unanswered`` (the dialog closes),
    ``close`` (the palette), ``arm`` or ``leave``. ``count``: presses in quick succession.
    """
    if count >= CTRL_C_LEAVES:
        return "leave"
    if state.typing and state.draft:
        action = "clear"
    elif state.stops:
        action = "stop"
    elif state.dialog:
        action = "unanswered"
    elif state.picking:
        action = "close"
    else:
        return "leave" if arm.press(LEAVE, "", now) else "arm"
    arm.clear()
    return action
