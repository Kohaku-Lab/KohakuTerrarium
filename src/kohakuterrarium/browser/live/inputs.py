"""What the user can do in a browser that is shown to them, checked."""

import base64
import binascii
import re
from typing import Any

from kohakuterrarium.screen.errors import InputLeftOutError
from kohakuterrarium.utils.search_engine import search_page

BUTTONS = ("left", "right", "middle")
HISTORY = ("back", "forward", "reload")
MAX_TEXT_CHARS = 100_000
MAX_NOTCHES = 100
# ``shop.example``, ``10.0.0.2``, ``localhost`` or ``[::1]``, perhaps with a port.
HOST = re.compile(
    r"(localhost|\[[0-9a-f:.]+\]|(\d{1,3}\.){3}\d{1,3}"
    r"|([^\s/?#:@.]+\.)+(?!\d+\.?(:|$))[^\s/?#:@.]{2,}\.?)(:\d+)?",
    re.IGNORECASE,
)
HERE = re.compile(r"(localhost|\[::1\]|127\.[\d.]+)(:\d+)?", re.IGNORECASE)
SCHEME = re.compile(r"about:|[a-z][a-z0-9+.-]*://", re.IGNORECASE)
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
        case "file":
            place = {name: _whole(step, name) for name in ("file", "at")}
            named = {"name": _text(step, "name"), "data": _bytes(step.get("data"))}
            return {"do": kind, **place, **named}
        case "files":
            sizes = step.get("sizes")
            if not isinstance(sizes, list) or any(
                type(one) is not int for one in sizes
            ):
                raise InputLeftOutError("sizes are whole numbers")
            return {"do": kind, "sizes": sizes}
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
    """What was typed into the address line as a URL; words become a search for them."""
    typed = typed.strip()
    if SCHEME.match(typed):
        return typed
    host = re.split(r"[/?#]", typed, maxsplit=1)[0]
    if not HOST.fullmatch(host):
        return search_page(typed)
    return f"{'http' if HERE.fullmatch(host) else 'https'}://{typed}"


def _point(step: dict[str, Any], size: tuple[int, int]) -> dict[str, float]:
    point = {}
    for side, length in zip(("x", "y"), size):
        value = step.get(side)
        if type(value) not in (int, float) or not 0 <= value < length:
            raise InputLeftOutError("the point is not on the page")
        point[side] = value
    return point


def _whole(step: dict[str, Any], name: str) -> int:
    value = step.get(name)
    if type(value) is not int or value < 0:
        raise InputLeftOutError(f"{name} is a whole number")
    return value


def _bytes(value: Any) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (TypeError, ValueError, binascii.Error):
        raise InputLeftOutError("a piece of a file is base64") from None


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
