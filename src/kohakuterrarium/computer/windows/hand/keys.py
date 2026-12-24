"""The names of keys, as a step and as the menu of a program write them."""

MODIFIERS = {
    **{"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt"},
    **{"option": "alt", "win": "win", "super": "win", "meta": "win", "cmd": "win"},
    # in the menus of programs in German and French
    **{"strg": "ctrl", "umschalt": "shift", "maj": "shift"},
}
KEYS = {
    **{"enter": "return", "esc": "escape", "del": "delete", "page_up": "pageup"},
    **{"page_down": "pagedown", "arrowup": "up", "arrowdown": "down"},
    **{"arrowleft": "left", "arrowright": "right"},
}


def split_keys(keys: str) -> tuple[list[str], str]:
    """``ctrl+shift+s`` as the held keys and the one that is pressed."""
    held, pressed = [], ""
    for name in keys.lower().replace("++", "+plus").split("+"):
        name = name.strip()
        if name in MODIFIERS:
            held.append(MODIFIERS[name])
        elif name:
            pressed = KEYS.get(name, name)
    return held, pressed
