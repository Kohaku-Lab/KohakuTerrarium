"""The other packages that a package names in ``packages:`` of its manifest, or uses."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.packages.locations import get_package_root
from kohakuterrarium.packages.sources import name_in

# A reference to a package, in quotes: YAML has no word that begins with ``@``.
_REFERENCE = re.compile(r"""["']@([\w.-]+)/\w""")
_COMMENT = re.compile(r"(?m)(?:^|(?<=\s))#.*$")
_CONFIGS = ("creatures/*/config.y*ml", "terrariums/*/terrarium.y*ml")


@dataclass(frozen=True)
class Needed:
    """Another package: its ``name`` here, and the ``source`` that installs it."""

    name: str
    source: str


def without_comments(yaml_text: str) -> str:
    """The text with every line in its place, less what a comment says."""
    return _COMMENT.sub("", yaml_text)


def named_in(manifest: dict[str, Any]) -> list[Needed]:
    """The packages under ``packages:``, each what ``kt install`` takes, or ``name`` and
    ``from`` where the address has another name."""
    found = []
    given = manifest.get("packages")
    for one in given if isinstance(given, list) else ():
        one = one if isinstance(one, dict) else {"from": one}
        source = str(one.get("from") or "").strip()
        name = str(one.get("name") or name_in(source)).strip()
        if name:
            found.append(Needed(name, source or f"@{name}"))
    return found


def missing(needed: Iterable[Needed]) -> list[Needed]:
    return [one for one in needed if get_package_root(one.name) is None]


def notes_on_use(root: Path, manifest: dict[str, Any], name: str) -> list[str]:
    """What the configs in ``root`` take from packages that are neither installed nor
    named in the manifest."""
    known = {name, str(manifest.get("name")), *(one.name for one in named_in(manifest))}
    notes = []
    for config in (file for kind in _CONFIGS for file in sorted(root.glob(kind))):
        text = without_comments(config.read_text("utf-8", errors="replace"))
        for other in dict.fromkeys(_REFERENCE.findall(text)):
            if other not in known and get_package_root(other) is None:
                file = config.relative_to(root).as_posix()
                notes.append(f"{file} uses the package {other}, which is not installed")
    return notes


__all__ = ["Needed", "missing", "named_in", "notes_on_use", "without_comments"]
