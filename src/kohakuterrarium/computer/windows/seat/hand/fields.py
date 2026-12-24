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
# Browsers tell of their fields only from a moment after the first question.
WAKES_S, AGAIN_S, ANSWER_S = 0.8, 0.1, 0.7


class Fields(Automation):
    """Asks Windows about the element that has the keyboard."""

    def takes_text(self) -> bool:
        """``False`` too when a program does not tell, as games and Blender do not."""
        until = time.monotonic() + WAKES_S
        while (said := self.answer(ANSWER_S, False, self._focused)) is None:
            if time.monotonic() > until:
                return False
            time.sleep(AGAIN_S)
        return said

    def _focused(self) -> bool | None:
        """``None`` when the answer is only about the frame around the content."""
        element = self._automation.get(_FOCUSED)

        def about(number: int) -> int:
            value = Variant()
            element.call(_PROPERTY, ctypes.c_int(number), ctypes.pointer(value))
            is_number = value.kind == NUMBER
            return value.number & (0xFFFFFFFF if is_number else 0xFFFF)

        if about(_CAN_BE_EDITED):
            return not (about(_HAS_VALUE) and about(_READ_ONLY))
        is_frame = about(KIND) == _PANE and not about(_TAKES_FOCUS)
        return None if is_frame else False
