"""The controls of the page that a guide can point at; the page reads the same file."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

LIST = Path(__file__).with_name("controls.json")
# What a page says that ends a step; the page has them too (``pointing.js``).
DONE = ("click", "filled", "gone", "next", "did")
# The part of the settings page of any setting; its place is that of the setting.
SETTING = "setting:"


@dataclass(frozen=True)
class Control:
    """``name`` ends with ':' when it is one of many and goes on with whose it is.

    ``behind`` names the control that has to be used before this one is in the page,
    ``then`` the ones that make use of what this one did.
    """

    name: str
    place: str
    done: str
    what: str
    opens: bool = False
    behind: str = ""
    then: tuple[str, ...] = ()


@cache
def controls() -> dict[str, Control]:
    known = json.loads(LIST.read_text("utf-8"))
    return {
        name: Control(name, **{**about, "then": tuple(about.get("then", ()))})
        for name, about in known.items()
    }


def control_of(name: str) -> Control | None:
    """The control a step names, such as ``key.edit:openai``."""
    kind, colon, whose = name.partition(":")
    found = controls().get(kind + colon)
    return found if found is not None and bool(colon) == bool(whose) else None


__all__ = ["DONE", "SETTING", "Control", "control_of", "controls"]
