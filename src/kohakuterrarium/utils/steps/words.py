"""The words of ``browser_act`` and ``computer_do``, side by side.

A model that knows one of the tools writes its words in the other. Each tool shows
only its own, and :func:`own_words` turns those of the other into them.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

BROWSER, COMPUTER = "browser", "computer"
# What names the kind of a step, and the list of all steps, the tool's own word first.
KIND_WORDS = {BROWSER: ("kind", "do", "action"), COMPUTER: ("do", "kind", "action")}
LIST_WORDS = {BROWSER: ("actions", "steps"), COMPUTER: ("steps", "actions")}
# Kinds that do the same under another word: browser, computer.
KINDS = (("press", "key"), ("hover", "move"))
# Words of other tools for opening an address.
OPEN_WORDS = ("navigate", "goto")

# Key names: as a browser writes them, and as a computer does.
KEYS = (
    ("Control", "ctrl"),
    ("Alt", "alt"),
    ("Shift", "shift"),
    ("Meta", "win"),
    ("Enter", "enter"),
    ("Escape", "esc"),
    ("Tab", "tab"),
    ("Space", "space"),
    ("Backspace", "backspace"),
    ("Delete", "delete"),
    ("Insert", "insert"),
    ("ArrowUp", "up"),
    ("ArrowDown", "down"),
    ("ArrowLeft", "left"),
    ("ArrowRight", "right"),
    ("Home", "home"),
    ("End", "end"),
    ("PageUp", "pageup"),
    ("PageDown", "pagedown"),
)
_BROWSER_KEYS = {
    **{word: own for own, word in KEYS},
    **{own.lower(): own for own, _ in KEYS},
    **{"return": "Enter", "del": "Delete", "cmd": "Meta", "super": "Meta"},
}
# What a condition is made of, in either tool.
_PARTS = (
    *("text", "text_gone", "window", "window_gone", "changed", "still", "file"),
    *("control", "control_gone", "role", "name", "row", "nth", "region"),
)
_NOTHING = (None, "", 0, False, [], {})


def _same(value: Any) -> Any:
    return value


def browser_keys(value: Any) -> Any:
    """``ctrl+a`` as a browser writes it, ``Control+a``."""
    if not isinstance(value, str) or value in ("", "+"):
        return value
    head, plus = (value[:-2], ["+"]) if value.endswith("++") else (value, [])
    parts = [part.strip() for part in head.split("+") if part.strip()] + plus
    return "+".join(_BROWSER_KEYS.get(part.lower(), part) for part in parts)


def _held(value: Any) -> Any:
    """Modifiers of a browser click out of ``ctrl+shift``."""
    return browser_keys(value).split("+") if isinstance(value, str) else value


def _joined(value: Any) -> Any:
    return "+".join(map(str, value)) if isinstance(value, (list, tuple)) else value


def _times(factor: float) -> Callable[[Any], Any]:
    def scaled(value: Any) -> Any:
        try:
            return float(value) * factor
        except (TypeError, ValueError):
            return value

    return scaled


def _double(value: Any) -> Any:
    """``count`` of a click as ``double``; a number that is neither stays as it is."""
    return {"1": False, "2": True}.get(str(value), value)


def _count(value: Any) -> Any:
    return 2 if value is True or str(value).lower() == "true" else 1


@dataclass(frozen=True)
class Field:
    """One field of a kind under both words, and what turns its value into the other."""

    browser: str
    computer: str
    to_browser: Callable[[Any], Any] = _same
    to_computer: Callable[[Any], Any] = _same


# By the browser's word for the kind.
FIELDS: dict[str, tuple[Field, ...]] = {
    "open": (Field("url", "text"),),
    "press": (Field("key", "keys", browser_keys),),
    "click": (
        Field("double", "count", _double, _count),
        Field("modifiers", "with", _held, _joined),
    ),
    "wait": (Field("seconds", "ms", _times(0.001), _times(1000)),),
}


class WordsError(ValueError):
    """A step says two different things under two words; the text names them."""


def own_words(step: Mapping[str, Any], tool: str) -> dict[str, Any]:
    """``step`` with every word of the other tool replaced by the one ``tool`` uses.

    Unknown words stay for the tool to judge. ``WordsError`` when a thing is given
    under both words and they do not mean the same.
    """
    own = dict(step)
    kind = _kind(own, tool)
    if kind is None:
        return own
    shared = kind if tool == BROWSER else _translated(kind, COMPUTER, BROWSER)
    if tool == BROWSER and kind == "check" and own.get("that") not in _NOTHING:
        kind = shared = own["kind"] = "wait"
    if tool == COMPUTER and kind == "check":
        _move(own, "that", "until", _same)
        _gather(own, "that")
        return own
    if kind == "repeat":
        _move(own, "steps", "actions", _same)
    for field in FIELDS.get(shared, ()):
        mine, theirs, turned = (
            (field.browser, field.computer, field.to_browser)
            if tool == BROWSER
            else (field.computer, field.browser, field.to_computer)
        )
        _move(own, mine, theirs, turned)
    if kind in ("wait", "repeat"):
        # a check of the computer has its condition under ``that``
        _move(own, "until", "that", _same)
    if kind == "wait" and (tool == COMPUTER or own.get("until") in _PARTS):
        _gather(own, "until")
    return own


def own_list(args: Mapping[str, Any], tool: str) -> dict[str, Any]:
    """The arguments of a call with its list under the word ``tool`` uses."""
    own = dict(args)
    mine, theirs = LIST_WORDS[tool]
    if own.get(mine) in _NOTHING and own.get(theirs) not in _NOTHING:
        own[mine] = own.pop(theirs)
    return own


def _other(tool: str) -> str:
    return COMPUTER if tool == BROWSER else BROWSER


def _translated(kind: str, of: str, to: str) -> str:
    """The word ``to`` uses for a kind that may be written in the words of ``of``."""
    if kind in OPEN_WORDS:
        return "open"
    column = 0 if of == BROWSER else 1
    return next((pair[1 - column] for pair in KINDS if pair[column] == kind), kind)


def _kind(own: dict[str, Any], tool: str) -> str | None:
    """Put the kind under the tool's own word and return it."""
    mine = KIND_WORDS[tool][0]
    given = {word: own.pop(word) for word in KIND_WORDS[tool] if own.get(word)}
    for word in KIND_WORDS[tool]:
        own.pop(word, None)
    if not given:
        return None
    named = {
        word: _translated(kind, _other(tool), tool) if isinstance(kind, str) else kind
        for word, kind in given.items()
    }
    first, *rest = named
    for word in rest:
        if named[word] != named[first]:
            raise WordsError(
                f"{first} says {given[first]!r} and {word} says {given[word]!r}; "
                f"give one {mine}"
            )
    own[mine] = named[first]
    return named[first] if isinstance(named[first], str) else None


def _move(
    own: dict[str, Any], mine: str, theirs: str, turned: Callable[[Any], Any]
) -> None:
    if theirs not in own:
        return
    value = own.pop(theirs)
    if value in _NOTHING:
        return
    value = turned(value)
    if own.get(mine) not in _NOTHING and own[mine] != value:
        raise WordsError(f"{mine} and {theirs} say different things; give {mine} only")
    own[mine] = value


def _gather(own: dict[str, Any], mine: str) -> None:
    """Take the parts of a condition that stand beside the step into its condition."""
    parts = {name: own[name] for name in _PARTS if own.get(name) not in _NOTHING}
    said = own.get(mine)
    if said in _NOTHING:
        said = {}
    elif isinstance(said, str) and said in _PARTS:
        said = {"that": said}
    elif not isinstance(said, Mapping) or set(parts) != {"region"}:
        return
    if parts:
        for name in _PARTS:
            own.pop(name, None)
        own[mine] = {**said, **parts}
