"""The input method of the user, set to plain letters for a moment; main thread only."""

import ctypes
from ctypes import c_bool, c_int32, c_void_p

from kohakuterrarium.computer.macos.hand.system import core

_LAYOUT = "TISTypeKeyboardLayout"

_carbon = core.library("Carbon")
_current = core.function(_carbon, "TISCopyCurrentKeyboardInputSource", c_void_p)
_plain = core.function(
    _carbon, "TISCopyCurrentASCIICapableKeyboardLayoutInputSource", c_void_p
)
_list = core.function(_carbon, "TISCreateInputSourceList", c_void_p, c_void_p, c_bool)
_property = core.function(
    _carbon, "TISGetInputSourceProperty", c_void_p, c_void_p, c_void_p
)
_select = core.function(_carbon, "TISSelectInputSource", c_int32, c_void_p)
_KIND = c_void_p.in_dll(_carbon, "kTISPropertyInputSourceType")
_ID = c_void_p.in_dll(_carbon, "kTISPropertyInputSourceID")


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
