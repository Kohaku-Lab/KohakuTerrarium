"""What the built-in tools and plugins and their options are called, in the languages of KT.

One JSON file per language, read by the terminal UI here and by the web page
(``scripts/vite-texts.mjs``). ``settings.moduleInfo.<type>.<name>`` says what a module
does, a sub-agent only when it is the built-in one, ``….<option>.label``, ``.doc`` and ``.value.<value>`` speak of an option of it;
``settings.moduleField.<option>`` and ``settings.moduleValue.<value>`` of one that several
modules share. English has only what is said better than in the module itself.
A package brings files of its own (``packages/words.py``); what they say comes with the
declaration of the option as ``i18n``.
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

ENGLISH = "en"


@cache
def _words(language: str) -> dict[str, str]:
    file = Path(__file__).with_name(f"{language}.json")
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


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


def editor_kind(spec: dict[str, Any]) -> str:
    """What a form edits an option as: its type, or ``dict`` for a list of such."""
    kind = str(spec.get("type", "string"))
    return "dict" if kind == "list" and spec.get("item_type") == "dict" else kind


__all__ = ["ModuleWords", "editor_kind"]
