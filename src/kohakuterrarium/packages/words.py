"""What a package calls its plugins, tools and sub-agents and their options, by language.

A package may have a folder ``module_words`` beside its manifest with one JSON file per
language, ``zh-TW.json`` for example. The keys are those of KT's own words
(``builtins/module_words``): ``settings.moduleInfo.<type>.<name>`` says what a module does,
``….<option>.label``, ``.doc``, ``.placeholder`` and ``.value.<value>`` speak of an option,
``settings.moduleField.<option>.<part>`` and ``settings.moduleValue.<value>`` of one that
several modules of the package share. What no file says is shown as the code says it.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.resolve import declared_by
from kohakuterrarium.packages.walk import is_gone, list_packages
from kohakuterrarium.utils.file.parsed import ParsedFile
from kohakuterrarium.utils.language import LANGUAGES, other_languages

FOLDER = "module_words"
# The type of a module, and the list of the manifest it stands in.
LISTED = {
    "plugin": "plugins",
    "tool": "tools",
    "native_tool": "tools",
    "subagent": "subagents",
}


@dataclass(frozen=True)
class Place:
    """One text about an option: its label, doc or placeholder, or the name of a value;
    ``keys`` are where a file may say it, the first one first."""

    option: str
    part: str
    value: str | None
    keys: tuple[str, str]


@dataclass(frozen=True)
class Said:
    """What a package says of one module: what it does, by language, and of each option,
    by language, its ``label``, ``doc``, ``placeholder`` and the ``labels`` of its values.
    """

    about: dict[str, str] = field(default_factory=dict)
    options: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)


def about_gone(text: str, language: str) -> str:
    """``text``, the description of a plugin that is gone, as its package says it in
    ``language``."""
    for package in list_packages():
        for entry in package.get("plugins") or ():
            if is_gone(entry) and str(entry.get("description") or "").strip() == text:
                return other_languages(entry).get(language, text)
    return text


def about_key(module_type: str, name: str) -> str:
    """The key of what a module does; those of its options begin with it."""
    return f"settings.moduleInfo.{module_type}.{name}"


def places(module_type: str, name: str, schema: dict[str, Any]) -> Iterator[Place]:
    """Every text there may be about the options in ``schema``."""
    own = about_key(module_type, name)
    for option, spec in schema.items():
        for part in ("label", "doc", "placeholder"):
            shared = f"settings.moduleField.{option}.{part}"
            yield Place(option, part, None, (f"{own}.{option}.{part}", shared))
        for value in map(str, (spec or {}).get("values") or ()):
            shared = f"settings.moduleValue.{value}"
            yield Place(
                option, "labels", value, (f"{own}.{option}.value.{value}", shared)
            )


@lru_cache(maxsize=256)
def _file_at(path: str) -> ParsedFile:
    return ParsedFile(json.loads)


def read_words(file: Path) -> dict[str, Any]:
    """The texts of one language by key; raises OSError or ValueError (blocking)."""
    found = _file_at(str(file)).read(file)
    if not isinstance(found, dict):
        raise ValueError("This is not an object of keys and texts")
    return found


def _texts_of(package: str) -> dict[str, dict[str, str]]:
    """What the package says, by language and key; a file that cannot be read says nothing."""
    root, found = get_package_root(package), {}
    for language in LANGUAGES if root is not None else ():
        try:
            words = read_words(root / FOLDER / f"{language}.json")
        except (OSError, ValueError):
            continue
        found[language] = {
            key: text for key, text in words.items() if isinstance(text, str) and text
        }
    return found


def said_by_package(
    module_type: str,
    name: str,
    schema: dict[str, Any] | None = None,
    package: str = "",
) -> Said:
    """What the package that lists ``name`` says of it and of the options in ``schema``;
    only ``package`` when that is given (blocking)."""
    found = declared_by(LISTED[module_type], name)
    if found is None or package not in ("", found[0]):
        return Said()
    texts = _texts_of(found[0])
    own = about_key(module_type, name)
    about = {language: said[own] for language, said in texts.items() if own in said}
    options: dict[str, dict[str, dict[str, Any]]] = {}
    for place in places(module_type, name, schema or {}):
        for language, said in texts.items():
            text = next((said[key] for key in place.keys if key in said), None)
            if text is None:
                continue
            words = options.setdefault(place.option, {}).setdefault(language, {})
            if place.value is None:
                words[place.part] = text
            else:
                words.setdefault(place.part, {})[place.value] = text
    return Said({**about, **other_languages(found[1])}, options)


__all__ = [
    "FOLDER",
    "Place",
    "Said",
    "about_key",
    "places",
    "read_words",
    "said_by_package",
]
