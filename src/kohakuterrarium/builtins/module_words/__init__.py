"""What the built-in tools and plugins and their options are called, in the languages of KT.

One JSON file per language, read by the terminal UI here and by the web page
(``scripts/vite-texts.mjs``). ``settings.moduleInfo.<type>.<name>`` says what a module
does, a sub-agent only when it is the built-in one, ``….<option>.label``, ``.doc`` and ``.value.<value>`` speak of an option of it;
``settings.moduleField.<option>`` and ``settings.moduleValue.<value>`` of one that several
modules share. English has only what is said better than in the module itself.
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
        own = str(self._module.get("description") or "")
        return (self._find(self._name) or own) if self._known else own

    def option(self, key: str, part: str) -> str | None:
        """The ``label`` or ``doc`` of an option; None: only the module itself says it."""
        return self._of(f"{key}.{part}", f"settings.moduleField.{key}.{part}")

    def value(self, key: str, value: str) -> str | None:
        """What a value to choose is called."""
        return self._of(f"{key}.value.{value}", f"settings.moduleValue.{value}")

    def _of(self, own: str, shared: str) -> str | None:
        if not self._known:
            return None
        return self._find(f"{self._name}.{own}") or self._find(shared)

    def _find(self, key: str) -> str | None:
        return _words(self._language).get(key) or _words(ENGLISH).get(key)


__all__ = ["ModuleWords"]
