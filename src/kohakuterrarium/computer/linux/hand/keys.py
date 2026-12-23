"""Key names as models and people write them, and the X keys they stand for."""

from Xlib import XK

NAMES = {
    "ctrl": "Control_L",
    "control": "Control_L",
    "shift": "Shift_L",
    "alt": "Alt_L",
    "option": "Alt_L",
    "super": "Super_L",
    "win": "Super_L",
    "cmd": "Super_L",
    "meta": "Super_L",
    "enter": "Return",
    "return": "Return",
    "esc": "Escape",
    "escape": "Escape",
    "tab": "Tab",
    "space": "space",
    "backspace": "BackSpace",
    "delete": "Delete",
    "del": "Delete",
    "insert": "Insert",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "arrowup": "Up",
    "arrowdown": "Down",
    "arrowleft": "Left",
    "arrowright": "Right",
    "home": "Home",
    "end": "End",
    "pageup": "Prior",
    "pagedown": "Next",
    "page_up": "Prior",
    "page_down": "Next",
    "capslock": "Caps_Lock",
    "printscreen": "Print",
    "menu": "Menu",
    "plus": "plus",
    "minus": "minus",
}
# Keysyms of characters outside Latin-1 are their code point above this.
UNICODE_KEYSYM = 0x01000000


def split(combo: str) -> list[str]:
    """The keys of ``ctrl+shift+s``; a ``+`` at the end is the plus key itself."""
    if combo == "+":
        return ["+"]
    head, plus, last = combo.rpartition("+")
    if plus and not last:
        return [*split(head.rstrip("+")), "+"] if head.rstrip("+") else ["+"]
    return [part.strip() for part in combo.split("+") if part.strip()]


def char_keysym(char: str) -> int:
    """The keysym that types ``char``."""
    code = ord(char)
    if char == "\t":
        return XK.XK_Tab
    if 0x20 <= code <= 0x7E or 0xA0 <= code <= 0xFF:
        return code
    return UNICODE_KEYSYM | code


def keysym(name: str) -> int:
    """The keysym of a key called ``name``, 0 when there is none."""
    if len(name) == 1:
        return char_keysym(name)
    known = NAMES.get(name.lower())
    if known:
        return XK.string_to_keysym(known)
    for spelling in (name, name.lower(), name.upper(), name.capitalize()):
        if found := XK.string_to_keysym(spelling):
            return found
    return 0
