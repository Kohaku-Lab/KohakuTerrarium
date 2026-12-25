"""The kinds of steps, their fields, and the conditions that steps wait for."""

from dataclasses import dataclass

# What a list of steps does when a new window appears.
GO, STOP = "go", "stop"
BUTTONS = ("left", "middle", "right")
LANGUAGES = ("bash", "python")

NUMBER, WHOLE, TEXT, POINT_LIST = "number", "whole", "text", "points"
REGION, CONDITION, STEPS = "region", "condition", "steps"
# The fields of a click on a text, and how it is looked for.
READ = ("text", "region", "nth", "timeout")


@dataclass(frozen=True)
class Kind:
    """One kind of step: the fields it must have, and those it may have."""

    needs: tuple[str, ...] = ()
    may: tuple[str, ...] = ()
    # does something on the screen, so later pictures may differ because of it
    acts: bool = True

    @property
    def fields(self) -> frozenset[str]:
        return frozenset(self.needs + self.may)


KINDS: dict[str, Kind] = {
    "click": Kind(may=("x", "y", *READ, "button", "count", "with", "ms")),
    "move": Kind(may=("x", "y", "path", "ms")),
    "down": Kind(may=("x", "y", "button")),
    "up": Kind(may=("x", "y", "button")),
    "drag": Kind(("path",), ("button", "with", "ms")),
    "scroll": Kind(may=("x", "y", "dx", "dy", "with")),
    "key": Kind(("keys",), ("count", "ms")),
    "menu": Kind(("text",)),
    "open": Kind(("text",), ("arguments", "timeout")),
    "type": Kind(("text",), ("ms",)),
    "wait": Kind(may=("ms", "until", "timeout"), acts=False),
    "check": Kind(("that",), ("timeout",), acts=False),
    "hold": Kind(("keys", "steps")),
    "repeat": Kind(("steps",), ("times", "until")),
    "picture": Kind(may=("region",), acts=False),
    "listen": Kind(("seconds",), acts=False),
    "run": Kind(("code",), ("language", "timeout")),
}
# Those of every whole screen, where a menu opens under the pointer; a script opens
# programs where a place has no ``open``, and not every place has a sound of its own.
OF_A_DESKTOP = frozenset(KINDS) - {"menu", "open", "listen"}
# Steps this package does itself; the rest go to the screen.
OWN = frozenset({"wait", "check", "hold", "repeat", "picture", "listen"})

FIELDS: dict[str, str] = {
    "x": NUMBER,
    "y": NUMBER,
    "button": TEXT,
    "count": WHOLE,
    "with": TEXT,
    "ms": NUMBER,
    "path": POINT_LIST,
    "dx": WHOLE,
    "dy": WHOLE,
    "keys": TEXT,
    "text": TEXT,
    "arguments": TEXT,
    "until": CONDITION,
    "that": CONDITION,
    "timeout": NUMBER,
    "times": WHOLE,
    "seconds": NUMBER,
    "nth": WHOLE,
    "steps": STEPS,
    "region": REGION,
    "code": TEXT,
    "language": TEXT,
}

CONDITIONS: dict[str, str] = {
    "window": TEXT,
    "window_gone": TEXT,
    "text": TEXT,
    "text_gone": TEXT,
    "changed": "flag",
    "still": NUMBER,
    "file": TEXT,
}
FORM = 'Write one condition, such as {"text_gone": "Loading"}; there are ' + ", ".join(
    CONDITIONS
)
