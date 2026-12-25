"""Keys as the entrance of a browser wants them."""

from typing import Any

HELD = {"alt": 1, "ctrl": 2, "win": 4, "shift": 8}
# The name of a key in a page, its code, and the number Windows has for it.
_NAMED = {
    "return": ("Enter", "Enter", 13),
    "escape": ("Escape", "Escape", 27),
    "tab": ("Tab", "Tab", 9),
    "space": (" ", "Space", 32),
    "backspace": ("Backspace", "Backspace", 8),
    "delete": ("Delete", "Delete", 46),
    "insert": ("Insert", "Insert", 45),
    "home": ("Home", "Home", 36),
    "end": ("End", "End", 35),
    "pageup": ("PageUp", "PageUp", 33),
    "pagedown": ("PageDown", "PageDown", 34),
    "left": ("ArrowLeft", "ArrowLeft", 37),
    "up": ("ArrowUp", "ArrowUp", 38),
    "right": ("ArrowRight", "ArrowRight", 39),
    "down": ("ArrowDown", "ArrowDown", 40),
    "plus": ("+", "Equal", 187),
}
# The other signs of an American keyboard: without and with Shift.
_SIGNS = {
    **{"-_": ("Minus", 189), "=+": ("Equal", 187), "[{": ("BracketLeft", 219)},
    **{"]}": ("BracketRight", 221), "\\|": ("Backslash", 220)},
    **{";:": ("Semicolon", 186), "'\"": ("Quote", 222), ",<": ("Comma", 188)},
    **{".>": ("Period", 190), "/?": ("Slash", 191), "`~": ("Backquote", 192)},
}
_ABOVE_DIGITS = ")!@#$%^&*("
_TYPED = {"Enter": "\r", "Tab": "\t"}


def key_event(held: list[str], key: str) -> dict[str, Any] | None:
    """What to send for a key with others held; ``None`` for one that is not known."""
    if (found := _found(key.lower(), "shift" in held)) is None:
        return None
    name, code, number = found
    event = {
        "key": name,
        "code": code,
        "windowsVirtualKeyCode": number,
        "modifiers": sum(HELD[one] for one in set(held)),
    }
    text = _TYPED.get(name, name if len(name) == 1 else "")
    if text and not {"ctrl", "alt", "win"} & set(held):
        event["text"] = text
    return event


def _found(key: str, shift: bool) -> tuple[str, str, int] | None:
    if key in _NAMED:
        return _NAMED[key]
    if key[:1] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return key.upper(), key.upper(), 111 + int(key[1:])
    if len(key) != 1:
        return None
    if key.isascii() and key.isalpha():
        return key.upper() if shift else key, f"Key{key.upper()}", ord(key.upper())
    if key.isascii() and key.isdigit():
        return _ABOVE_DIGITS[int(key)] if shift else key, f"Digit{key}", ord(key)
    for signs, (code, number) in _SIGNS.items():
        if key in signs:
            return signs[1] if shift else key, code, number
    return None
