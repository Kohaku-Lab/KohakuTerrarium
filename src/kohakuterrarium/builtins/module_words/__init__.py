"""What the built-in tools and plugins and their options are called, in the languages of KT.

One JSON file per language, read by the terminal UI here and by the web page
(``scripts/vite-texts.mjs``). ``settings.moduleInfo.<type>.<name>`` says what a module
does, a sub-agent only when it is the built-in one, ``….<option>.label``, ``.doc`` and ``.value.<value>`` speak of an option of it;
``settings.moduleField.<option>`` and ``settings.moduleValue.<value>`` of one that several
modules share. English has only what is said better than in the module itself.
Plugins ``listed`` under one name are one entry to the user: ``settings.moduleGroup.<group>.label``
and ``.doc`` name it, and ``….part`` a plugin in it. ``….standing.<standing>`` says what a
plugin does now, ``settings.moduleHeld`` of one that keeps tools back and says nothing.
A package brings files of its own (``packages/words.py``); what they say comes with the
declaration of the option as ``i18n``.
"""

import json
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.wording.language import LANGUAGES

ENGLISH = "en"


@cache
def _words(language: str) -> dict[str, str]:
    file = Path(__file__).with_name(f"{language}.json")
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def about_built_in(kind: str, name: str) -> dict[str, str]:
    """What a tool, sub-agent or plugin of KT does, by language, said to a person."""
    key = f"settings.moduleInfo.{kind}.{name}"
    return {one: said for one in LANGUAGES if (said := _words(one).get(key))}


class ModuleWords:
    """The words for one module in ``language``; its own ones where there are none."""

    def __init__(self, module: dict[str, Any], language: str) -> None:
        self._module = module
        self._name = f"settings.moduleInfo.{module.get('type')}.{module.get('name')}"
        self._language = language
        # A project or a plugin may name a sub-agent as it likes.
        strange = (
            module.get("type") == "subagent"
            and (module.get("origin") or {}).get("kind") != "builtin"
        )
        self._known = not strange and self._find(self._name) is not None

    @property
    def about(self) -> str:
        if self._known:
            return self._find(self._name)
        said = self._module.get("description_i18n") or {}
        return said.get(self._language) or str(self._module.get("description") or "")

    @property
    def group(self) -> str:
        """What the entry is called that it is a part of; empty when it stands alone."""
        return self._of_group("label") or str(self._module.get("group") or "")

    @property
    def group_about(self) -> str:
        return self._of_group("doc")

    @property
    def part(self) -> str:
        """What it is called inside that entry."""
        said = self._find(f"{self._name}.part") if self._known else None
        return said or str(self._module.get("name"))

    @property
    def called(self) -> str:
        """Its name where it stands in a line of its own."""
        group = self.group
        return f"{group}: {self.part}" if group else str(self._module.get("name"))

    @property
    def standing(self) -> str:
        """What it does for its creature now, where there are words for it."""
        now = self._module.get("standing")
        return self._known and self._find(f"{self._name}.standing.{now}") or ""

    @property
    def held(self) -> str:
        """That it keeps tools back, without a reason."""
        return self._find("settings.moduleHeld").format(name=self._module.get("name"))

    def _of_group(self, what: str) -> str:
        group = self._module.get("group")
        return self._find(f"settings.moduleGroup.{group}.{what}") or "" if group else ""

    def option(
        self, key: str, part: str, spec: dict[str, Any] | None = None
    ) -> str | None:
        """The ``label`` or ``doc`` of the option that ``spec`` declares; None: nobody
        says it."""
        spec = spec or {}
        own = spec.get(part) or (spec.get("description") if part == "doc" else None)
        return (
            next((said[part] for said in self._in_package(spec) if part in said), None)
            or self._of(f"{key}.{part}", f"settings.moduleField.{key}.{part}")
            or own
        )

    def value(
        self, key: str, value: str, spec: dict[str, Any] | None = None
    ) -> str | None:
        """What a value to choose is called."""
        spec = spec or {}
        named = [said.get("labels") or {} for said in self._in_package(spec)]
        return (
            next((labels[value] for labels in named if value in labels), None)
            or self._of(f"{key}.value.{value}", f"settings.moduleValue.{value}")
            or (spec.get("labels") or {}).get(value)
        )

    def _in_package(self, spec: dict[str, Any]) -> list[dict[str, Any]]:
        """What the package of the module says of an option, in the language first."""
        said = spec.get("i18n") or {}
        return [said[one] for one in (self._language, ENGLISH) if one in said]

    def _of(self, own: str, shared: str) -> str | None:
        if not self._known:
            return None
        return self._find(f"{self._name}.{own}") or self._find(shared)

    def _find(self, key: str) -> str | None:
        return _words(self._language).get(key) or _words(ENGLISH).get(key)


def why_held(
    tool: dict[str, Any], modules: Iterable[dict[str, Any]], language: str
) -> str:
    """Why the creature has not got ``tool`` now though it is on: what the plugin of
    ``modules`` that keeps it back says of itself. Empty when nothing keeps it back."""
    plugin = holder_of(tool, modules)
    if plugin is None:
        return ""
    words = ModuleWords(plugin, language)
    return words.standing or words.held


def holder_of(
    tool: dict[str, Any], modules: Iterable[dict[str, Any]]
) -> dict[str, Any] | None:
    """The plugin that keeps ``tool`` back."""
    name = tool.get("held_back_by")
    if not name:
        return None
    there = (m for m in modules if m.get("type") == "plugin" and m["name"] == name)
    return next(there, {"type": "plugin", "name": name})


def together(modules: Iterable[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The entries of a list of modules for a user: those of one group are one, where its
    first stands, and so are the tools that one plugin keeps back; any other module is one
    by itself, and an unlisted one is none."""
    entries: dict[Any, list[dict[str, Any]]] = {}
    for module in modules:
        if module.get("listed") is False:
            continue
        held = module.get("held_back_by")
        alone = ("held", held) if held else (module.get("type"), module.get("name"))
        entries.setdefault(module.get("group") or alone, []).append(module)
    return [
        sorted(entry, key=lambda m: m.get("group_order", 0))
        for entry in entries.values()
    ]


def editor_kind(spec: dict[str, Any]) -> str:
    """What a form edits an option as: its type, or ``dict`` for a list of such."""
    kind = str(spec.get("type", "string"))
    return "dict" if kind == "list" and spec.get("item_type") == "dict" else kind


__all__ = ["ModuleWords", "editor_kind", "holder_of", "together", "why_held"]
