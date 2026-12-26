"""A pack of stickers: a folder with pictures and one file that says what each shows.

``stickers.json`` holds ``title``, ``by``, ``license``, ``link``, ``version`` and::

    "words": {"happy": ["glad", "smile"]},
    "names": {"cat": {"en": "The cat"}},
    "licenses": {"cat": {"license": "CC0", "link": "https://..."}},
    "stickers": [{"file": "a/cat.webp", "who": ["cat"],
                  "says": {"en": "The cat is happy"}, "find": ["happy", "purr"]}]

``says`` is a text, or one for each language; it stands in a message for the picture.
``find`` are the words it is found by, the best first; one that is in ``words`` stands
for all of those. ``names`` says who is meant by an id in ``who``; KT's figures have
their names already. ``licenses`` are those of the stickers that show somebody, where it
is another one than that of the pack.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from kohakuterrarium.utils.file.atomic import read_json
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PACK_FILE = "stickers.json"
PICTURES = {
    ".webp": "image/webp",
    ".png": "image/png",
    ".gif": "image/gif",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
# The language of a text that is the same in all.
ANY = "en"
SAYS_CHARS = 120
_UNFIT = re.compile(r"[\[\]<>`\s]+")


@dataclass(frozen=True)
class Sticker:
    """One picture; ``says`` holds its words by language, ``find`` every word it is found by."""

    key: str
    path: Path
    who: tuple[str, ...]
    says: dict[str, str]
    find: tuple[str, ...]

    def words(self, language: str = ANY) -> str:
        """What it says in ``language``, or in one it has words for."""
        says = self.says
        return says.get(language) or says.get(ANY) or next(iter(says.values()))

    def token(self, language: str = ANY) -> str:
        """How it stands in a text of ``language``."""
        return token(self.words(language))


@dataclass(frozen=True)
class Pack:
    id: str
    title: str
    by: str = ""
    license: str = ""
    link: str = ""
    version: int = 1
    names: dict[str, dict[str, str]] = field(default_factory=dict)
    # By who is on a sticker, as ``{license, link}``.
    licenses: dict[str, dict[str, str]] = field(default_factory=dict)
    stickers: list[Sticker] = field(default_factory=list)


def token(says: str) -> str:
    """How the sticker with these words stands in a text."""
    return f"[sticker: {says}]"


def read_pack(folder: Path, name: str) -> Pack | None:
    """The pack in ``folder`` under the id ``name``, None when there is none (blocking).

    A sticker that is not whole is left out.
    """
    try:
        said = read_json(folder / PACK_FILE)
    except (OSError, ValueError) as exc:
        logger.warning("A sticker pack cannot be read", pack=name, error=str(exc))
        return None
    if not isinstance(said, dict) or not isinstance(said.get("stickers"), list):
        logger.warning("A sticker pack has no list of stickers", pack=name)
        return None
    groups = said.get("words") if isinstance(said.get("words"), dict) else {}
    found: dict[str, Sticker] = {}
    for one in said["stickers"]:
        sticker = _sticker(folder, name, one, groups) if isinstance(one, dict) else None
        if sticker is None or sticker.key in found:
            logger.warning("A sticker was left out", pack=name, sticker=str(one)[:80])
            continue
        found[sticker.key] = sticker
    version = said.get("version")
    return Pack(
        id=name,
        title=str(said.get("title") or name),
        by=str(said.get("by") or ""),
        license=str(said.get("license") or ""),
        link=_web_address(said.get("link")),
        version=version if isinstance(version, int) else 1,
        names=_names(said.get("names")),
        licenses=_licenses(said.get("licenses")),
        stickers=list(found.values()),
    )


def _sticker(
    folder: Path, pack: str, one: dict[str, Any], groups: dict[str, Any]
) -> Sticker | None:
    file = PurePosixPath(str(one.get("file") or ""))
    if file.is_absolute() or ".." in file.parts or ":" in str(file):
        return None
    path = folder / file
    says = _by_language(one.get("says"))
    if not says or path.suffix.lower() not in PICTURES or not path.is_file():
        return None
    find: list[str] = []
    for word in _texts(one.get("find")):
        find += _texts(groups.get(word)) or [word]
    return Sticker(
        key=f"{pack}/{file.stem}",
        path=path,
        who=tuple(_texts(one.get("who"))),
        says=says,
        find=tuple(dict.fromkeys(find)),
    )


def _names(said: Any) -> dict[str, dict[str, str]]:
    rows = said.items() if isinstance(said, dict) else ()
    return {who: name for who, text in rows if (name := _by_language(text))}


def _licenses(said: Any) -> dict[str, dict[str, str]]:
    rows = said.items() if isinstance(said, dict) else ()
    return {
        who: {"license": name, "link": _web_address(one.get("link"))}
        for who, one in rows
        if isinstance(one, dict) and (name := str(one.get("license") or ""))
    }


def _by_language(said: Any) -> dict[str, str]:
    """A text, or one for each language, as it may stand in a message."""
    rows = said if isinstance(said, dict) else {ANY: said}
    return {
        str(language): words
        for language, text in rows.items()
        if isinstance(text, str)
        and (words := _UNFIT.sub(" ", text).strip()[:SAYS_CHARS].strip())
    }


def _texts(value: Any) -> list[str]:
    rows = value if isinstance(value, list) else [value]
    return [row for row in rows if isinstance(row, str) and row]


def _web_address(value: Any) -> str:
    return value if isinstance(value, str) and value.startswith("https://") else ""


__all__ = ["ANY", "PACK_FILE", "PICTURES", "Pack", "Sticker", "read_pack", "token"]
