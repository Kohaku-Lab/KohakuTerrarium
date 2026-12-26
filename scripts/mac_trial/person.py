"""The person at the Mac: types as a keyboard does, and turns input methods on.

What it types goes to the desktop on the monitor, so it stops when another account has it.
"""

import argparse
import sys
import time
from ctypes import c_bool, c_int32, c_uint16, c_uint32, c_uint64, c_ulong, c_void_p

from report import is_in_front

from kohakuterrarium.computer.macos.hand.system import core, letters

PINYIN = "com.apple.inputmethod.SCIM.ITABC"
# The state of the keyboard itself, and the place where its events come in.
DEVICES, FIRST = 1, 0
KEYS = {
    **{"a": 0, "s": 1, "d": 2, "h": 4, "o": 31, "u": 32, "i": 34, "n": 45},
    **{"b": 11, "c": 8, "q": 12, "2": 19, "space": 49, "return": 36},
    **{"up": 126, "down": 125},
}
HELD = {"option": 1 << 19, "ctrl": 1 << 18, "cmd": 1 << 20}

_cg, _carbon = core.library("CoreGraphics"), core.library("Carbon")
_source = core.function(_cg, "CGEventSourceCreate", c_void_p, c_int32)
_key = core.function(
    _cg, "CGEventCreateKeyboardEvent", c_void_p, c_void_p, c_uint16, c_bool
)
_post = core.function(_cg, "CGEventPost", None, c_uint32, c_void_p)
_flags = core.function(_cg, "CGEventSetFlags", None, c_void_p, c_uint64)
_write = core.function(
    _cg, "CGEventKeyboardSetUnicodeString", None, c_void_p, c_ulong, c_void_p
)
_all = core.function(_carbon, "TISCreateInputSourceList", c_void_p, c_void_p, c_bool)
_enable = core.function(_carbon, "TISEnableInputSource", c_int32, c_void_p)
_select = core.function(_carbon, "TISSelectInputSource", c_int32, c_void_p)
_property = core.function(
    _carbon, "TISGetInputSourceProperty", c_void_p, c_void_p, c_void_p
)
_ID = c_void_p.in_dll(_carbon, "kTISPropertyInputSourceID")


def _send(event: int) -> None:
    if not is_in_front():
        sys.exit("Another account has the monitor now.")
    _post(FIRST, event)


def write(text: str) -> None:
    source = _source(DEVICES)
    for letter in text:
        units = letter.encode("utf-16-le")
        for down in (True, False):
            event = _key(source, 0, down)
            _write(event, len(units) // 2, units)
            # else it carries on what was held with the key before
            _flags(event, 0)
            _send(event)
            core.release(event)
        time.sleep(0.03)


def press(names: list[str], pause: float) -> None:
    """Press keys such as ``a`` and ``option+up``."""
    source = _source(DEVICES)
    for name in names:
        *held, key = name.split("+")
        for down in (True, False):
            event = _key(source, KEYS[key], down)
            _flags(event, sum(HELD[one] for one in held))
            _send(event)
            core.release(event)
        time.sleep(pause)


def use(name: str) -> str:
    """Enable and turn on an input method; the name of the one that is on then."""
    with core.owned(_all(None, True)) as sources:
        for source in core.items_of(sources):
            if core.text_of(_property(source, _ID)).startswith(name):
                print("enabled:", _enable(source), "selected:", _select(source))
    time.sleep(1)
    return letters.in_use()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--press", nargs="*", default=[])
    parser.add_argument("--type", default="", help="text, before the keys")
    parser.add_argument("--pause", type=float, default=0.1)
    parser.add_argument("--method", default="")
    asked = parser.parse_args()
    if asked.method:
        print(use(asked.method))
    write(asked.type)
    press(asked.press, asked.pause)


if __name__ == "__main__":
    main()
