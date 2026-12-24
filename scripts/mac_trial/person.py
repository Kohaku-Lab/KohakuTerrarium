"""The person at the Mac: types as a keyboard does, and turns input methods on."""

import argparse
import time
from ctypes import c_bool, c_int32, c_uint16, c_uint32, c_void_p

from kohakuterrarium.computer.macos.hand.system import core, letters

PINYIN = "com.apple.inputmethod.SCIM.ITABC"
# The state of the keyboard itself, and the place where its events come in.
DEVICES, FIRST = 1, 0
KEYS = {
    **{"a": 0, "s": 1, "d": 2, "h": 4, "o": 31, "u": 32, "i": 34, "n": 45},
    "space": 49,
}

_cg, _carbon = core.library("CoreGraphics"), core.library("Carbon")
_source = core.function(_cg, "CGEventSourceCreate", c_void_p, c_int32)
_key = core.function(
    _cg, "CGEventCreateKeyboardEvent", c_void_p, c_void_p, c_uint16, c_bool
)
_post = core.function(_cg, "CGEventPost", None, c_uint32, c_void_p)
_all = core.function(_carbon, "TISCreateInputSourceList", c_void_p, c_void_p, c_bool)
_enable = core.function(_carbon, "TISEnableInputSource", c_int32, c_void_p)
_select = core.function(_carbon, "TISSelectInputSource", c_int32, c_void_p)
_property = core.function(
    _carbon, "TISGetInputSourceProperty", c_void_p, c_void_p, c_void_p
)
_ID = c_void_p.in_dll(_carbon, "kTISPropertyInputSourceID")


def press(names: list[str], pause: float) -> None:
    source = _source(DEVICES)
    for name in names:
        for down in (True, False):
            event = _key(source, KEYS[name], down)
            _post(FIRST, event)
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
    parser.add_argument("--pause", type=float, default=0.1)
    parser.add_argument("--method", default="")
    asked = parser.parse_args()
    if asked.method:
        print(use(asked.method))
    press(asked.press, asked.pause)


if __name__ == "__main__":
    main()
