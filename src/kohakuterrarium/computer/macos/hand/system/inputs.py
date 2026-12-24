"""What the hands of the user do: how often, never which key."""

from ctypes import c_bool, c_double, c_int32, c_uint32, c_uint64

from kohakuterrarium.computer.macos.hand.system import core

# The state of the devices themselves; what one program sends to another is not in it.
_DEVICES = 1
_LEFT_DOWN, _RIGHT_DOWN, _KEY_DOWN, _OTHER_DOWN = 1, 3, 10, 25
_BUTTONS = (_LEFT_DOWN, _RIGHT_DOWN, _OTHER_DOWN)
_COMMAND = 0x00100000

_cg = core.library("CoreGraphics")
_counter = core.function(
    _cg, "CGEventSourceCounterForEventType", c_uint32, c_int32, c_uint32
)
_since = core.function(
    _cg, "CGEventSourceSecondsSinceLastEventType", c_double, c_int32, c_uint32
)
_is_down = core.function(_cg, "CGEventSourceButtonState", c_bool, c_int32, c_uint32)
_flags = core.function(_cg, "CGEventSourceFlagsState", c_uint64, c_int32)


def keys_pressed() -> int:
    return _counter(_DEVICES, _KEY_DOWN)


def buttons_pressed() -> int:
    return sum(_counter(_DEVICES, kind) for kind in _BUTTONS)


def is_held() -> bool:
    """Whether a button of the mouse is down."""
    return any(_is_down(_DEVICES, button) for button in range(3))


def is_switching() -> bool:
    """Whether Command is down, with which people go from program to program."""
    return bool(_flags(_DEVICES) & _COMMAND)


def untouched_s() -> float:
    """How long no key and no button was pressed."""
    return min(_since(_DEVICES, kind) for kind in (*_BUTTONS, _KEY_DOWN))
