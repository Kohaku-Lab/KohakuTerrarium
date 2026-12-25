"""The sentences about a config value of the wrong kind."""

import json
import sys
from collections.abc import Callable, Hashable, Iterable, Iterator
from contextlib import contextmanager
from typing import Any

import yaml

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.wording.near_words import close_to

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # type: ignore

A_LIST = "a list"
A_MAPPING = "a mapping of keys and values"
A_NAME = "a name"
A_NUMBER = "a number"
A_TEXT = "a text"

_LONGEST_VALUE = 40


def kind_of(value: Any) -> str:
    """What was written, in the words of someone reading the file."""
    match value:
        case None:
            return "empty"
        case bool():
            return "true" if value else "false"
        case int() | float():
            return f"the number {value}"
        case str():
            cut = value[:_LONGEST_VALUE] + (
                "..." if len(value) > _LONGEST_VALUE else ""
            )
            return f"the text {cut!r}"
        case list() | tuple():
            return A_LIST if value else "an empty list"
        case dict():
            return "a mapping" if value else "an empty mapping"
    return type(value).__name__


def did_you_mean(name: Any, known: Iterable[str]) -> str:
    """What to put behind a sentence about an unknown ``name``, perhaps nothing."""
    meant = close_to(name, known)
    return f"; did you mean '{meant}'?" if meant else ""


def wrong_kind(key: str, value: Any, wanted: str, example: str = "") -> str:
    """One sentence: ``key`` holds ``value`` where ``wanted`` belongs."""
    hint = f"; write for example `{example}`" if example else ""
    shown = key if key.startswith("the ") else f"`{key}`"
    return f"{shown} must be {wanted}, but it is {kind_of(value)}{hint}"


def wrong_list(key: str, value: Any, wanted: str, example: str, item: str) -> str:
    """One sentence about a list of ``item``, or about its first entry that is none."""
    if isinstance(value, list):
        fits = is_name if item == A_NAME else lambda one: isinstance(one, str)
        for i, one in enumerate(value):
            if not fits(one):
                return wrong_kind(f"{key}[{i}]", one, item, example)
    return wrong_kind(key, value, wanted, example)


def is_number(value: Any) -> bool:
    """Whether a limit may hold ``value``."""
    return isinstance(value, (int, float))


def is_name(value: Any) -> bool:
    """Whether ``value`` can name something."""
    return isinstance(value, Hashable)


class PlacedConfigError(ConfigError):
    """A ConfigError whose sentence begins with the file it is about."""


def at_place(place: str, sentence: str) -> ConfigError:
    """The error that says ``sentence`` of the file or creature ``place``."""
    return PlacedConfigError(f"{place}: {sentence}") if place else ConfigError(sentence)


@contextmanager
def told_with(place: str) -> Iterator[None]:
    """Name ``place`` in a ConfigError that does not say where it is from."""
    try:
        yield
    except ConfigError as exc:
        if type(exc) is not ConfigError or not place:
            raise
        raise at_place(place, str(exc)) from (exc.__cause__ or exc)


def not_valid(kind: str, fault: Any) -> str:
    """What a YAML parser said of a text and where, without the name of the file."""
    mark = fault.problem_mark or fault.context_mark
    spot = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
    return f"not valid {kind}{spot}: {fault.problem or fault.context}"


def parsed(kind: str, read: Callable[[], Any]) -> Any:
    """What ``read`` returns; ConfigError when the text is not valid ``kind``."""
    try:
        return read()
    except yaml.MarkedYAMLError as exc:
        raise ConfigError(not_valid(kind, exc)) from exc
    except (yaml.YAMLError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"not valid {kind}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"not saved as UTF-8: {exc}") from exc
