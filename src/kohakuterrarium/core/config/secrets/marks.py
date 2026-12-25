"""What a saved config has where a secret was, and how the secret comes back.

A mark ends the text it is in: ``[kept out of this file]``, or with the name under
which the key store of this computer has the text. What stands before it may be shown.
"""

import json
import re
from collections.abc import Callable, Collection, Mapping
from typing import Any

from kohakuterrarium.core.config.secrets.fields import (
    Place,
    change_secrets,
    is_open,
    name_in_list,
)
from kohakuterrarium.utils.env_interp import KEY_SETTINGS

_MARK = re.compile(
    r"(?P<shown>.*?) ?\[kept out of this file(?:: (?P<name>\S+))?\]", re.S
)

# Tells under which name a text is kept, None when it is not.
Keep = Callable[[Place, str], str | None]
# Gives the text of a place, by the name in its mark or by the place alone.
Find = Callable[[Place, str | None], str | None]


def mark(shown: str, name: str | None = None) -> str:
    """The text that stands for a secret; ``shown`` is what of it may be seen."""
    said = f"[kept out of this file: {name}]" if name else "[kept out of this file]"
    return f"{shown} {said}" if shown else said


def read_mark(text: Any) -> tuple[str, str | None] | None:
    """What a mark shows, and the name in it; None for any other value."""
    found = _MARK.fullmatch(text) if isinstance(text, str) else None
    return found and (found["shown"], found["name"])


def hide(
    config: Any,
    keep: Keep = lambda place, text: None,
    known: Collection[str] = (),
) -> Any:
    """``config`` with a mark for each secret; the marks in it already stay.

    ``known`` are texts that are secret wherever they stand.
    """

    def change(place: Place, text: str, shown: str) -> str:
        return text if read_mark(text) else mark(shown, keep(place, text))

    return change_secrets(config, change, known)


def fill(config: Any, find: Find) -> tuple[Any, dict[Place, tuple[str, str | None]]]:
    """``config`` with the secrets back, and :func:`read_mark` of each one not found.

    There, what the mark shows is left.
    """
    missing: dict[Place, tuple[str, str | None]] = {}

    def back(value: Any, place: Place) -> Any:
        if isinstance(value, dict):
            return {key: back(one, (*place, str(key))) for key, one in value.items()}
        if isinstance(value, (list, tuple)):
            return [
                back(one, (*place, name_in_list(one, i))) for i, one in enumerate(value)
            ]
        if (marked := read_mark(value)) is None:
            return value
        if (text := find(place, marked[1])) is not None:
            return text
        missing[place] = marked
        return marked[0]

    return back(config, ()), missing


def at_place(config: Any, place: Place) -> Any:
    """What ``config`` has at ``place``, None when there is nothing."""
    for step in place:
        if isinstance(config, Mapping):
            config = config.get(step)
        elif isinstance(config, (list, tuple)):
            named = (
                one for i, one in enumerate(config) if name_in_list(one, i) == step
            )
            config = next(named, None)
        else:
            return None
    return config


def surroundings(config: Any, place: Place) -> str:
    """What the secret at ``place`` is for, without any secret: its place, the whole
    entry of ``config`` that it lies in, and the address that the config names."""
    if not isinstance(config, Mapping) or not place:
        return ""
    entry = config.get(place[0])
    if isinstance(entry, (list, tuple)):
        named = [name_in_list(one, i) for i, one in enumerate(entry)]
        entry = [one for one, name in zip(entry, named) if name == place[1]]
    routes = {key: config.get(key) for key in KEY_SETTINGS}
    shown = fill(hide({**routes, place[0]: entry}), lambda at, name: None)[0]
    return json.dumps([place, shown], sort_keys=True, default=str)


def put_back(config: Any, marks: Mapping[Place, str]) -> Any:
    """``config`` with the ``marks`` where still nobody gave the secret."""
    if not marks:
        return config
    unfilled = {mark: (read_mark(mark) or ("",))[0] for mark in marks.values()}

    def again(value: Any, place: Place) -> Any:
        if isinstance(value, dict):
            return {key: again(one, (*place, str(key))) for key, one in value.items()}
        if isinstance(value, (list, tuple)):
            return [
                again(one, (*place, name_in_list(one, i)))
                for i, one in enumerate(value)
            ]
        marked = marks.get(place)
        return marked if marked and value == unfilled[marked] else value

    return again(config, ())


def as_variables(config: Any) -> Any:
    """``config`` with ``${NAME}`` for each secret, for a file that a person reads.

    An address loses its login.
    """

    def change(place: Place, text: str, shown: str) -> str:
        is_option = shown.endswith("=")
        if "://" in shown and not is_option:
            return shown
        named = f"${{{_variable(place, shown if is_option else '')}}}"
        return f"{shown}{named}" if is_option else named

    return fill(change_secrets(config, change), lambda place, name: None)[0]


_GENERIC = frozenset({"API_KEY", "KEY", "PASSWORD", "SECRET", "TOKEN", "AUTHORIZATION"})
_BLOCKS = frozenset({"options", "config", "env", "headers", "args"})


def _variable(place: Place, option: str) -> str:
    steps = [step for step in (*place, option.strip("-=")) if step not in _BLOCKS]
    steps = [step for step in steps if step and not step.isdigit()] or ["secret"]
    names = [re.sub(r"\W+", "_", step).strip("_").upper() for step in steps]
    return "_".join(names[-2:]) if names[-1] in _GENERIC else names[-1]


__all__ = [
    "as_variables",
    "at_place",
    "fill",
    "hide",
    "is_open",
    "mark",
    "put_back",
    "read_mark",
    "surroundings",
]
