"""Key names as models and people write them, and the numbers Android gives keys."""

import string

MODIFIERS = {
    "shift": (59, 0x41),
    "alt": (57, 0x12),
    "option": (57, 0x12),
    "ctrl": (113, 0x3000),
    "control": (113, 0x3000),
    "meta": (117, 0x30000),
    "super": (117, 0x30000),
    "win": (117, 0x30000),
    "cmd": (117, 0x30000),
}
NAMES = {
    # the keys of a phone
    "home": 3,
    "back": 4,
    "recents": 187,
    "overview": 187,
    "app_switch": 187,
    "menu": 82,
    "power": 26,
    "volumeup": 24,
    "volume_up": 24,
    "volumedown": 25,
    "volume_down": 25,
    "search": 84,
    "notifications": 83,
    # the keys of a keyboard
    "enter": 66,
    "return": 66,
    "tab": 61,
    "space": 62,
    "backspace": 67,
    "delete": 112,
    "del": 112,
    "insert": 124,
    "esc": 111,
    "escape": 111,
    "up": 19,
    "down": 20,
    "left": 21,
    "right": 22,
    "arrowup": 19,
    "arrowdown": 20,
    "arrowleft": 21,
    "arrowright": 22,
    "movehome": 122,
    "end": 123,
    "pageup": 92,
    "page_up": 92,
    "pagedown": 93,
    "page_down": 93,
    "capslock": 115,
    "plus": 81,
    "minus": 69,
    **{f"f{number}": 130 + number for number in range(1, 13)},
}
_SIGNS = {
    ",": 55,
    ".": 56,
    "`": 68,
    "-": 69,
    "=": 70,
    "[": 71,
    "]": 72,
    "\\": 73,
    ";": 74,
    "'": 75,
    "/": 76,
    "@": 77,
    "+": 81,
    "*": 17,
    "#": 18,
    " ": 62,
}


def split(combo: str) -> list[str]:
    """The keys of ``ctrl+shift+s``; a ``+`` at the end is the plus key itself."""
    if combo.endswith("+") and combo != "+":
        head = combo.rstrip("+")
        return [*split(head), "+"] if head else ["+"]
    if combo == "+":
        return ["+"]
    return [part.strip() for part in combo.split("+") if part.strip()]


def key_code(name: str) -> int | None:
    """Android's number of the key ``name``; ``None`` when there is none."""
    low = name.lower()
    if low in MODIFIERS:
        return MODIFIERS[low][0]
    if len(low) == 1 and low in string.ascii_lowercase:
        return 29 + ord(low) - ord("a")
    if len(low) == 1 and low in string.digits:
        return 7 + int(low)
    return NAMES.get(low, _SIGNS.get(low))


def modifier(name: str) -> int:
    """What holding the key ``name`` adds to other keys, 0 for most."""
    return MODIFIERS.get(name.lower(), (0, 0))[1]
