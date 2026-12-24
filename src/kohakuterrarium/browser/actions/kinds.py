"""The kinds of actions, their fields, and one validated action."""

import json
import re
from dataclasses import dataclass, field
from typing import Any

REPEAT_TIMES = 100
# Seconds a whole list may take, however well it goes on.
LONG_LIST_S = 600.0
MAX_TEXT_CHARS = 10000
SCROLL_DEFAULT_PX = 600
SCROLL_MAX_PX = 100000
NAME_SHOWN = 60
URL_SHOWN = 120
BUTTONS = ("left", "right", "middle")
MODIFIERS = ("Alt", "Control", "ControlOrMeta", "Meta", "Shift")
REF_PATTERN = re.compile(r"(?:f\d+)?e\d+")
# The fields that name a control by what the page calls it.
CALLED = ("role", "name", "row", "nth")
_TARGET = frozenset({"ref", *CALLED})
FIELDS: dict[str, frozenset[str]] = {
    "open": frozenset({"url"}),
    "click": _TARGET | {"x", "y", "button", "double", "modifiers"},
    "type": _TARGET | {"text", "secret", "submit", "slowly"},
    "select": _TARGET | {"values"},
    "check": _TARGET | {"checked"},
    "press": _TARGET | {"key"},
    "hover": _TARGET | {"x", "y"},
    "scroll": _TARGET | {"x", "y", "dx", "dy"},
    "drag": frozenset({"ref", "x", "y", "to", "to_x", "to_y"}),
    "upload": _TARGET | {"x", "y", "files"},
    "wait": frozenset({"until", "timeout", "seconds", "text", "text_gone"}),
    "repeat": frozenset({"steps", "times", "until"}),
    "dialog": frozenset({"accept", "text"}),
}
KINDS = tuple(FIELDS)
CONDITIONS = ("text", "text_gone", "control", "control_gone")
FORM = (
    'write one condition, such as {"text_gone": "Loading"} or '
    '{"control": {"name": "Next"}}; there are ' + ", ".join(CONDITIONS)
)
ACTION_NEUTRALS: dict[str, Any] = {
    "url": "",
    "ref": "",
    "role": "",
    "name": "",
    "row": "",
    "nth": 0,
    "x": 0,
    "y": 0,
    "button": "left",
    "double": False,
    "modifiers": [],
    "text": "",
    "secret": "",
    "submit": False,
    "slowly": False,
    "values": [],
    "checked": True,
    "key": "",
    "dx": 0,
    "dy": 0,
    "to": "",
    "to_x": 0,
    "to_y": 0,
    "files": [],
    "seconds": 0,
    "text_gone": "",
    "until": {},
    "timeout": 0,
    "steps": [],
    "times": 0,
    "accept": True,
}
ALL_FIELDS = frozenset().union(*FIELDS.values())


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _quoted(name: str) -> str:
    return json.dumps(_cut(name, NAME_SHOWN), ensure_ascii=False) if name else ""


@dataclass(frozen=True)
class Control:
    """A control named as the page shows it; ``row`` and ``nth`` pick one of several.

    ``row`` is text that stands in the same row, ``nth`` counts from 1.
    """

    role: str = ""
    name: str = ""
    nth: int | None = None
    row: str = ""

    def __str__(self) -> str:
        said = " ".join(part for part in (self.role, _quoted(self.name)) if part)
        if self.row:
            said += f" in the row with {_quoted(self.row)}"
        return f"{said} (nth {self.nth})" if self.nth else said


@dataclass(frozen=True)
class Condition:
    """What a ``wait`` or ``repeat`` goes on until: a text or a control, there or gone."""

    text: str | None = field(default=None, repr=False)
    control: Control | None = None
    gone: bool = False

    def __str__(self) -> str:
        what = "text" if self.control is None else str(self.control)
        return f"{what} gone" if self.gone else what


@dataclass(frozen=True)
class Action:
    """One validated action; fields a kind does not use keep their defaults."""

    index: int
    kind: str
    url: str | None = None
    ref: str | None = None
    control: Control | None = None
    x: float | None = None
    y: float | None = None
    button: str = "left"
    double: bool = False
    modifiers: tuple[str, ...] = ()
    text: str | None = field(default=None, repr=False)
    secret: str | None = None
    submit: bool = False
    slowly: bool = False
    values: tuple[str, ...] = ()
    checked: bool = True
    key: str | None = None
    dx: float = 0.0
    dy: float = 0.0
    to: str | None = None
    to_x: float | None = None
    to_y: float | None = None
    files: tuple[int, ...] = ()
    until: Condition | None = None
    timeout: float | None = None
    seconds: float | None = None
    steps: tuple["Action", ...] = ()
    times: int = REPEAT_TIMES
    accept: bool = True

    @property
    def target(self) -> str:
        """The ref or the control the action is for, ``""`` when it has neither."""
        return self.ref or (str(self.control) if self.control else "")

    @property
    def label(self) -> str:
        """``click e5``, ``press Enter``: what was done, never what was typed."""
        target = self.target
        match self.kind:
            case "open":
                return f"open {_cut(self.url or '', URL_SHOWN)}"
            case "press":
                return f"press {self.key}" + (f" on {target}" if target else "")
            case "type" if not target:
                return "type at the focus"
            case "click" | "hover" | "upload" if not target:
                return f"{self.kind} at ({self.x:g}, {self.y:g})"
            case "drag":
                start = target or f"({self.x:g}, {self.y:g})"
                end = self.to or f"({self.to_x:g}, {self.to_y:g})"
                return f"drag {start} to {end}"
            case "wait" if self.until is None:
                return f"wait {self.seconds:g} s"
            case "wait":
                return f"wait for {self.until}"
            case "repeat" if self.until is not None:
                return f"repeat until {self.until}"
            case "dialog":
                return "dialog accept" if self.accept else "dialog dismiss"
            case "scroll" if not target:
                at = "" if self.x is None else f" at ({self.x:g}, {self.y:g})"
                return f"scroll by ({self.dx:g}, {self.dy:g}){at}"
        return f"{self.kind} {target}" if target else self.kind
