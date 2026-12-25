"""The windows and fields of programs as macOS tells them for accessibility."""

import ctypes
from ctypes import c_bool, c_float, c_int32, c_uint32, c_void_p
from typing import Any

from kohakuterrarium.computer.macos.hand.system import core

ANSWER_S = 1.0
_POINT, _SIZE = 1, 2
_DONE = 0

_ax = core.library("ApplicationServices")
_of_app = core.function(_ax, "AXUIElementCreateApplication", c_void_p, c_int32)
_patience = core.function(
    _ax, "AXUIElementSetMessagingTimeout", c_int32, c_void_p, c_float
)
_copy = core.function(
    *(_ax, "AXUIElementCopyAttributeValue", c_int32),
    *(c_void_p, c_void_p, ctypes.POINTER(c_void_p)),
)
_set = core.function(
    _ax, "AXUIElementSetAttributeValue", c_int32, c_void_p, c_void_p, c_void_p
)
_can_set = core.function(
    *(_ax, "AXUIElementIsAttributeSettable", c_int32),
    *(c_void_p, c_void_p, ctypes.POINTER(ctypes.c_ubyte)),
)
_perform = core.function(_ax, "AXUIElementPerformAction", c_int32, c_void_p, c_void_p)
_window = core.function(
    _ax, "_AXUIElementGetWindow", c_int32, c_void_p, ctypes.POINTER(c_uint32)
)
_make = core.function(_ax, "AXValueCreate", c_void_p, c_uint32, c_void_p)
_take = core.function(_ax, "AXValueGetValue", c_bool, c_void_p, c_uint32, c_void_p)


class Element:
    """A window, a field or a button; what cannot be asked is ``None`` or empty."""

    def __init__(self, reference: int) -> None:
        self._reference = reference
        _patience(reference, ANSWER_S)

    def __del__(self) -> None:
        core.release(self._reference)

    @classmethod
    def of(cls, process: int) -> "Element":
        return cls(_of_app(process))

    def _asked(self, attribute: str) -> int | None:
        found = c_void_p()
        failed = _copy(self._reference, core.name(attribute), ctypes.byref(found))
        return None if failed else found.value

    def get(self, attribute: str) -> Any:
        """A text, a number or a truth."""
        with core.owned(self._asked(attribute)) as found:
            return core.value_of(found)

    def child(self, attribute: str) -> "Element | None":
        found = self._asked(attribute)
        return Element(found) if found else None

    def children(self, attribute: str) -> list["Element"]:
        with core.owned(self._asked(attribute)) as found:
            return [Element(core.retain(item)) for item in core.items_of(found)]

    def named(self, name: str, depth: int) -> "Element | None":
        """The part with this identifier, at most ``depth`` levels below."""
        for part in self.children("AXChildren") if depth else []:
            if part.get("AXIdentifier") == name:
                return part
            if (found := part.named(name, depth - 1)) is not None:
                return found
        return None

    def can_set(self, attribute: str) -> bool:
        said = ctypes.c_ubyte()
        failed = _can_set(self._reference, core.name(attribute), ctypes.byref(said))
        return not failed and bool(said.value)

    def switch(self, attribute: str, on: bool) -> bool:
        value = core.TRUE if on else core.FALSE
        return _set(self._reference, core.name(attribute), value) == _DONE

    def press(self) -> bool:
        return _perform(self._reference, core.name("AXPress")) == _DONE

    @property
    def window(self) -> int:
        """The number the window server gives this window; 0 for another element."""
        said = c_uint32()
        if _window is None or _window(self._reference, ctypes.byref(said)):
            return 0
        return said.value

    @property
    def box(self) -> tuple[int, int, int, int] | None:
        at, size = core.Point(), core.Size()
        parts = (("AXPosition", _POINT, at), ("AXSize", _SIZE, size))
        for attribute, kind, part in parts:
            with core.owned(self._asked(attribute)) as found:
                if not found or not _take(found, kind, ctypes.byref(part)):
                    return None
        return core.Rect(at, size).box

    def put(self, box: tuple[int, int, int, int]) -> bool:
        """Move and size a window; one that keeps its size only moves."""
        at, size = core.Point(*box[:2]), core.Size(*box[2:])
        done = True
        for attribute, kind, part in (
            ("AXSize", _SIZE, size),
            ("AXPosition", _POINT, at),
        ):
            with core.owned(_make(kind, ctypes.byref(part))) as value:
                failed = _set(self._reference, core.name(attribute), value)
                done = done and (failed == _DONE or attribute == "AXSize")
        return done
