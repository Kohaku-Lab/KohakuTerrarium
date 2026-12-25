"""The input method of the user, set to plain letters for a moment; main thread only."""

import ctypes
from ctypes import (
    POINTER,
    c_bool,
    c_int32,
    c_uint8,
    c_uint16,
    c_uint32,
    c_ulong,
    c_void_p,
)

from kohakuterrarium.computer.macos.hand import keys
from kohakuterrarium.computer.macos.hand.system import core

_LAYOUT = "TISTypeKeyboardLayout"
# The keys that write, and what is held with them as macOS counts it.
_WRITING = range(51)
_HELD = {(): 0, ("shift",): 2, ("option",): 8, ("shift", "option"): 10}
_SHOWN, _NO_DEAD_KEYS, _LONGEST = 3, 1, 4

_carbon = core.library("Carbon")
_current = core.function(_carbon, "TISCopyCurrentKeyboardInputSource", c_void_p)
_plain = core.function(
    _carbon, "TISCopyCurrentASCIICapableKeyboardLayoutInputSource", c_void_p
)
_list = core.function(_carbon, "TISCreateInputSourceList", c_void_p, c_void_p, c_bool)
_property = core.function(
    _carbon, "TISGetInputSourceProperty", c_void_p, c_void_p, c_void_p
)
_keyboard = core.function(_carbon, "TISCopyCurrentKeyboardLayoutInputSource", c_void_p)
_kind_of_keyboard = core.function(_carbon, "LMGetKbdType", c_uint8)
_translate = core.function(
    *(_carbon, "UCKeyTranslate", c_int32, c_void_p, c_uint16, c_uint16, c_uint32),
    *(c_uint32, c_uint32, POINTER(c_uint32), c_ulong, POINTER(c_ulong), c_void_p),
)
_bytes = core.function(
    core.library("CoreFoundation"), "CFDataGetBytePtr", c_void_p, c_void_p
)
_select = core.function(_carbon, "TISSelectInputSource", c_int32, c_void_p)
_KIND = c_void_p.in_dll(_carbon, "kTISPropertyInputSourceType")
_ID = c_void_p.in_dll(_carbon, "kTISPropertyInputSourceID")
_KEYS = c_void_p.in_dll(_carbon, "kTISPropertyUnicodeKeyLayoutData")


def _said(source: int | None, what: ctypes.c_void_p) -> str:
    return core.text_of(_property(source, what)) if source else ""


def in_use() -> str:
    """The name of the keyboard layout or the input method that is on."""
    core.hear_news()
    with core.owned(_current()) as source:
        return _said(source, _ID)


def composes() -> bool:
    """Whether an input method is on, which makes words of its own out of keys."""
    core.hear_news()
    with core.owned(_current()) as source:
        kind = _said(source, _KIND)
    return bool(kind) and kind != _LAYOUT


def use_plain() -> str:
    """Turn a plain layout on; what was on before, or nothing when that failed."""
    before = in_use()
    with core.owned(_plain()) as layout:
        if not layout or _select(layout):
            return ""
    core.hear_news()
    return before


def use(name: str) -> bool:
    """Turn the layout or input method with this name on."""
    with core.owned(_list(None, False)) as sources:
        for source in core.items_of(sources):
            if _said(source, _ID) == name:
                return _select(source) == 0
    return False


def keys_of(sign: str) -> tuple[list[str], str] | None:
    """The keys to hold and the one to press for ``sign`` on the layout in use, which
    may be its own name; ``None`` where no key has it."""
    core.hear_news()
    with core.owned(_keyboard()) as source:
        data = _property(source, _KEYS) if source else None
        if not data:
            return [], sign
        layout = {
            held: {
                number: written
                for number in _WRITING
                if (written := _written(_bytes(data), number, state))
            }
            for held, state in _HELD.items()
        }
    return keys.keys_of(sign, layout)


def _written(layout: int, number: int, state: int) -> str:
    """What a key writes with the held keys of ``state``."""
    dead, length = c_uint32(), c_ulong()
    units = (c_uint16 * _LONGEST)()
    failed = _translate(
        *(layout, number, _SHOWN, state, _kind_of_keyboard(), _NO_DEAD_KEYS),
        *(ctypes.byref(dead), _LONGEST, ctypes.byref(length), units),
    )
    if failed:
        return ""
    said = bytes(units)[: 2 * min(length.value, _LONGEST)].decode("utf-16-le", "ignore")
    return said if said.isprintable() and not said.isspace() else ""
