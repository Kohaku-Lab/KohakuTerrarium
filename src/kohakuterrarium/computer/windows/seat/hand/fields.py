"""Whether the text cursor stands in a field that takes text."""

import ctypes
import time

from kohakuterrarium.computer.windows.hand.automation import (
    KIND,
    NUMBER,
    Automation,
    Variant,
)

_FOCUSED, _PROPERTY = 8, 10
_CAN_BE_EDITED, _HAS_VALUE, _READ_ONLY, _TAKES_FOCUS = 30149, 30043, 30046, 30009
_PANE = 50033
# Browsers tell of their fields only from a moment after the first question; a busy
# program takes longer to answer at all.
WAKES_S, BUSY_S, AGAIN_S = 0.8, 4.0, 0.1
_FRAME, _NO_ANSWER = "frame", "no answer"


class Fields(Automation):
    """Asks Windows about the element that has the keyboard."""

    def takes_text(self) -> bool:
        """``False`` too when a program does not tell, as games and Blender do not."""
        started = time.monotonic()
        while True:
            said = self.answer(BUSY_S, _NO_ANSWER, self._focused)
            passed = time.monotonic() - started
            if isinstance(said, bool):
                return said
            if passed > (WAKES_S if said == _FRAME else BUSY_S):
                return False
            time.sleep(AGAIN_S)

    def _focused(self) -> bool | str:
        """Whether it is a field for text, or that only the frame around it answered."""
        element = self._automation.get(_FOCUSED)

        def about(number: int) -> int:
            value = Variant()
            element.call(_PROPERTY, ctypes.c_int(number), ctypes.pointer(value))
            is_number = value.kind == NUMBER
            return value.number & (0xFFFFFFFF if is_number else 0xFFFF)

        if about(_CAN_BE_EDITED):
            return not (about(_HAS_VALUE) and about(_READ_ONLY))
        is_frame = about(KIND) == _PANE and not about(_TAKES_FOCUS)
        return _FRAME if is_frame else False
