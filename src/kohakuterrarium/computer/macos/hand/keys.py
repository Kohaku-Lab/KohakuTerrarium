"""The names of keys as a step writes them, and those that are not for one program."""

MODIFIERS = {
    **{"cmd": "cmd", "command": "cmd", "super": "cmd", "meta": "cmd", "win": "cmd"},
    **{"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "fn": "fn"},
    **{"alt": "option", "option": "option", "opt": "option"},
}
# On a Mac the driver calls both keys delete; these names are clear.
KEYS = {
    **{"enter": "return", "esc": "escape", "del": "forward_delete"},
    **{"delete": "forward_delete", "backspace": "backspace"},
    **{"page_up": "pageup", "page_down": "pagedown", "plus": "+", "minus": "-"},
    **{"arrowup": "up", "arrowdown": "down"},
    **{"arrowleft": "left", "arrowright": "right"},
}
_ARROWS = ("up", "down", "left", "right")
# Shortcuts that macOS itself takes, whatever program is in front.
OF_MACOS = frozenset(
    {("cmd", "space"), ("cmd", "option", "space"), ("ctrl", "cmd", "space")}
    | {("cmd", "tab"), ("cmd", "shift", "tab"), ("cmd", "option", "escape")}
    | {("cmd", "option", "d"), ("ctrl", "cmd", "q"), ("cmd", "shift", "q")}
    | {("ctrl", arrow) for arrow in _ARROWS}
    | {("cmd", "shift", number) for number in "345"}
)
OF_MACOS = frozenset(frozenset(keys) for keys in OF_MACOS)
# What these do reaches every window of a program, those of the user too.
OF_ALL_WINDOWS = frozenset(
    frozenset(keys)
    for keys in (
        *(("cmd", "q"), ("cmd", "option", "q"), ("cmd", "h"), ("cmd", "option", "h")),
        ("cmd", "option", "w"),
        ("cmd", "option", "m"),
    )
)


# What the keys with signs are called on a US keyboard, by their number.
_US_SIGNS = {
    **{24: "=", 27: "-", 30: "]", 33: "[", 39: "'", 41: ";", 42: "\\"},
    **{43: ",", 44: "/", 47: ".", 50: "`"},
}

# What each key writes by its number, for each set of keys held besides.
Layout = dict[tuple[str, ...], dict[int, str]]


def split_keys(keys: str) -> tuple[list[str], str]:
    """``cmd+shift+s`` as the held keys and the one that is pressed."""
    held, pressed = [], ""
    for name in keys.lower().replace("++", "+plus").split("+"):
        name = name.strip()
        if name in MODIFIERS:
            held.append(MODIFIERS[name])
        elif name:
            pressed = KEYS.get(name, name)
    return held, pressed


def writes(held: list[str], key: str) -> bool:
    """Whether the key puts a letter into a text, which an input method would take."""
    return len(key) == 1 and not set(held) - {"shift"}


def keys_of(sign: str, layout: Layout) -> tuple[list[str], str] | None:
    """The keys to hold and the one to press for ``sign``; ``None`` where no key has it."""
    plain = layout[()]
    for held, written in layout.items():
        for number, one in written.items():
            if one != sign or number not in plain:
                continue
            name = plain[number]
            # the driver takes a plus for shift and =, wherever it lies
            if (sign, held, name) == ("+", ("shift",), "="):
                return [], sign
            if name == "+" and _US_SIGNS.get(number, "+") not in plain.values():
                name = _US_SIGNS.get(number, name)
            return list(held), name
    return None
