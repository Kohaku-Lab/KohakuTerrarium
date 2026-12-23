"""What a group of settings takes, and what a change of it was."""

import asyncio
import inspect
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.errors import InvalidRequestError

DEFAULT = "default"
YES = frozenset({"on", "true", "yes", "1"})
NO = frozenset({"off", "false", "no", "0"})
_LONGEST = 200


@dataclass(frozen=True)
class Changed:
    """One value that is different now, in words for the user and the diary.

    ``back`` are the values that undo it; without them ``note`` says what does.
    """

    name: str
    was: str
    now: str
    back: dict[str, Any] | None = None
    note: str = ""

    @property
    def text(self) -> str:
        return f"{self.name}: {self.was} → {self.now}"


@dataclass(frozen=True)
class Writer:
    """``takes`` says for each name what it may be; blocks. ``write`` changes the values
    and gives what is different now; it may be a coroutine, and a plain one may block.
    ``holds`` tells from when the new values count.
    """

    takes: Callable[[Any], dict[str, str]]
    write: Callable[[Any, dict[str, Any]], Any]
    holds: str


@dataclass(frozen=True)
class Value:
    """One value of a group: what it may be, how it is read, and ``parse`` for a new one."""

    name: str
    takes: str
    read: Callable[[Any], Any]
    parse: Callable[[Any], Any] = field(default=lambda given: given)


def group(
    values: Sequence[Value],
    save: Callable[[Any, dict[str, Any]], Any],
    holds: str,
    note: Callable[[], str] = str,
) -> Writer:
    """The writer of values that are saved together by ``save(here, {name: value})``.

    None brings a default back. ``note`` adds what else decides about them.
    """
    known = {value.name: value for value in values}

    def takes(here: Any) -> dict[str, str]:
        return {
            value.name: f"{value.takes}. Now: {said(value.read(here))}"
            for value in values
        }

    async def write(here: Any, given: dict[str, Any]) -> list[Changed]:
        only(given, known)
        new = {name: _parsed(known[name], value) for name, value in given.items()}
        before = await asyncio.to_thread(_read, here, known, new)
        if inspect.iscoroutinefunction(save):
            await save(here, new)
        else:
            await asyncio.to_thread(save, here, new)
        after = await asyncio.to_thread(_read, here, known, new)
        more = note()
        return [
            Changed(
                name, said(before[name]), said(after[name]), {name: before[name]}, more
            )
            for name in new
            if before[name] != after[name]
        ]

    return Writer(takes, write, holds)


def _read(here: Any, known: dict[str, Value], names: dict[str, Any]) -> dict[str, Any]:
    return {name: known[name].read(here) for name in names}


def _parsed(value: Value, given: Any) -> Any:
    if given is None or given == DEFAULT:
        return None
    try:
        return value.parse(given)
    except (ValueError, TypeError) as exc:
        raise InvalidRequestError(
            f"{value.name} takes {value.takes}, not {given!r}"
        ) from exc


def only(given: dict[str, Any], names: Any) -> None:
    """Refuse values that a group does not have."""
    strange = [name for name in given if name not in names]
    if strange:
        raise InvalidRequestError(
            f"It has no {', '.join(map(repr, strange))}; it takes: {', '.join(names)}"
        )


def said(value: Any) -> str:
    """A value in words."""
    if isinstance(value, bool):
        return "on" if value else "off"
    if value is None or value == "":
        return "none"
    if isinstance(value, float):
        return f"{value:g}"
    text = " ".join(str(value).split())
    return text if len(text) <= _LONGEST else text[:_LONGEST] + "…"


def switch(given: Any) -> bool:
    """On or off, however a caller writes it."""
    word = str(given).strip().lower()
    if word not in YES | NO:
        raise ValueError(given)
    return word in YES


def whole(given: Any) -> int:
    """A whole number, also as text."""
    if isinstance(given, bool) or (isinstance(given, float) and not given.is_integer()):
        raise ValueError(given)
    return int(given)


def one_of(*choices: str) -> Callable[[Any], str]:
    """One of ``choices``, in any spelling of upper and lower case."""
    known = {choice.lower(): choice for choice in choices}

    def parse(given: Any) -> str:
        word = str(given).strip().lower()
        if word not in known:
            raise ValueError(given)
        return known[word]

    return parse


__all__ = [
    "Changed",
    "Value",
    "Writer",
    "group",
    "one_of",
    "only",
    "said",
    "switch",
    "whole",
]
