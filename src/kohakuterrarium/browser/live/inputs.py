"""What the user can do in a browser that is shown to them, checked."""

from typing import Any

from kohakuterrarium.screen.errors import InputLeftOutError

BUTTONS = ("left", "right", "middle")
HISTORY = ("back", "forward", "reload")
MAX_TEXT_CHARS = 100_000
MAX_NOTCHES = 100
MODIFIERS = {
    "ctrl": "ControlOrMeta",
    "alt": "Alt",
    "shift": "Shift",
    "super": "Meta",
}
NAMED = (
    *("Enter", "Backspace", "Tab", "Escape", "Delete", "Insert", "Home", "End"),
    *("PageUp", "PageDown", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"),
    *("ContextMenu", *(f"F{number}" for number in range(1, 13))),
)
KEYS = {name.lower(): name for name in NAMED} | {"space": "Space"}


def checked(step: Any, size: tuple[int, int]) -> dict[str, Any]:
    """``step`` with the values of its kind; raises ``InputLeftOutError``."""
    if not isinstance(step, dict):
        raise InputLeftOutError("a step is an object")
    kind = step.get("do")
    match kind:
        case "move":
            return {"do": kind, **_point(step, size)}
        case "down" | "up" | "click":
            button = step.get("button", "left")
            return {"do": kind, **_point(step, size), "button": _one(button, BUTTONS)}
        case "scroll":
            turned = {side: _notches(step.get(side, 0)) for side in ("dx", "dy")}
            return {"do": kind, **_point(step, size), **turned}
        case "key":
            return {"do": kind, "keys": keys_of(_text(step, "keys"))}
        case "type":
            return {"do": kind, "text": _text(step, "text")}
        case "go":
            return {"do": kind, "url": address(_text(step, "url"))}
        case "history":
            return {"do": kind, "step": _one(step.get("step"), HISTORY)}
        case "tab" | "close_tab":
            return {"do": kind, "id": _text(step, "id")}
        case "new_tab":
            return {"do": kind}
        case "answer":
            text = step.get("text")
            told = text if isinstance(text, str) else None
            return {"do": kind, "accept": step.get("accept") is True, "text": told}
        case "choose" if type(step.get("index")) is int and step["index"] >= 0:
            return {"do": kind, "index": step["index"]}
    raise InputLeftOutError(f"a browser does not know the step {kind!r}")


def keys_of(keys: str) -> str:
    """``ctrl+shift+arrowleft`` as Playwright names it."""
    *held, key = (
        keys[:-2].split("+") + ["+"] if keys.endswith("++") else keys.split("+")
    )
    if any(name not in MODIFIERS for name in held):
        raise InputLeftOutError(f"no key is called {keys!r}")
    name = KEYS.get(key.lower(), key if len(key) == 1 else "")
    if not name:
        raise InputLeftOutError(f"no key is called {key!r}")
    return "+".join([*(MODIFIERS[one] for one in held), name])


def address(typed: str) -> str:
    """What was typed into the address line as a URL."""
    typed = typed.strip()
    if "://" in typed or typed.startswith("about:"):
        return typed
    host = typed.partition("/")[0].rpartition(":")[0] or typed.partition("/")[0]
    here = host in ("localhost", "[::1]") or host.startswith("127.")
    return f"{'http' if here else 'https'}://{typed}"


def _point(step: dict[str, Any], size: tuple[int, int]) -> dict[str, float]:
    point = {}
    for side, length in zip(("x", "y"), size):
        value = step.get(side)
        if type(value) not in (int, float) or not 0 <= value < length:
            raise InputLeftOutError("the point is not on the page")
        point[side] = value
    return point


def _notches(value: Any) -> int:
    if type(value) is not int:
        raise InputLeftOutError("a wheel turns by whole notches")
    return max(-MAX_NOTCHES, min(MAX_NOTCHES, value))


def _one(value: Any, known: tuple[str, ...]) -> str:
    if value not in known:
        raise InputLeftOutError(f"{value!r} is none of {', '.join(known)}")
    return value


def _text(step: dict[str, Any], name: str) -> str:
    value = step.get(name)
    if not isinstance(value, str) or not value or len(value) > MAX_TEXT_CHARS:
        raise InputLeftOutError(f"{name} is a text")
    return value
