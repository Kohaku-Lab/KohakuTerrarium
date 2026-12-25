"""The texts of a package for its modules that nobody will ever read."""

import json
from pathlib import Path
from typing import Any

from kohakuterrarium.package_check.fault import Faults
from kohakuterrarium.package_check.places import Lines
from kohakuterrarium.packages.words import FOLDER, about_key, places, read_words
from kohakuterrarium.utils.wording.language import LANGUAGES
from kohakuterrarium.utils.wording.near_words import close_to

_SHARED = ("settings.moduleField.", "settings.moduleValue.")


class WordsCheck:
    """Goes through the ``module_words`` of the package in ``root``."""

    def __init__(self, root: Path, faults: Faults) -> None:
        self.folder, self.faults = root / FOLDER, faults
        self._fitting: set[str] = set()
        self._unknown: tuple[str, ...] = ()

    def module(
        self, module_type: str, name: str, schema: dict[str, Any] | None
    ) -> None:
        """Take note of a module; ``schema`` is None when its options are not known."""
        own = about_key(module_type, name)
        self._fitting.add(own)
        if schema is None:
            # An option of it may be what a shared key speaks of.
            self._unknown += (f"{own}.", *_SHARED)
            return
        for place in places(module_type, name, schema):
            self._fitting.update(place.keys)

    def run(self) -> None:
        """Tell of each file and each key that says something about nothing."""
        for file in sorted(self.folder.glob("*.json")):
            if file.stem not in LANGUAGES:
                self._tell(
                    file,
                    1,
                    f"KT has no language `{file.stem}`; it has {', '.join(LANGUAGES)}",
                )
                continue
            try:
                words = read_words(file)
            except json.JSONDecodeError as error:
                self._tell(file, error.lineno, f"This is not JSON: {error.msg}")
            except (OSError, ValueError) as error:
                self._tell(file, 1, str(error))
            else:
                self._keys(file, words)

    def _keys(self, file: Path, words: dict[str, Any]) -> None:
        lines = Lines(file)
        for key, text in words.items():
            if not isinstance(text, str):
                self._tell(file, lines.at(key), f"`{key}` is not a text")
            elif key not in self._fitting and not key.startswith(self._unknown):
                near = close_to(key, self._fitting)
                said = f"Nothing in this package is called `{key}`"
                self._tell(
                    file,
                    lines.at(key),
                    f"{said}; did you mean `{near}`?" if near else said,
                )

    def _tell(self, file: Path, line: int, text: str) -> None:
        self.faults.add(file, line, text, minor=True)


__all__ = ["WordsCheck"]
