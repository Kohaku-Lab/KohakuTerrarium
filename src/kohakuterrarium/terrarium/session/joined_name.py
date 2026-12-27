"""Which name two sessions keep when they become one."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.session.named import NAME_BY_KEY
from kohakuterrarium.terrarium.session.split_name import SPLIT_NAME_KEY

NAME_KEYS = ("name", NAME_BY_KEY, SPLIT_NAME_KEY)
# The name a session has from another part of its team, and its own one.
LENT_NAME_KEY = "lent_name"


@dataclass(frozen=True)
class Named:
    """A session before it is joined with another one, by what it is called.

    ``created`` is when it was started, as its metadata says it.
    """

    graph_id: str
    name: str
    chosen: bool = False
    size: int = 1
    created: str = ""


def is_chosen(meta: Mapping[str, Any]) -> bool:
    """Whether a person gave the session its name.

    A file that does not say so has a chosen name when it is called neither like
    its team, nor like its creatures, nor by where it was split off.
    """
    name = meta.get("name")
    if not name:
        return False
    named, by = meta.get(NAME_BY_KEY) or ("", "")
    if named == name:
        return by == "user"
    if (meta.get(SPLIT_NAME_KEY) or ("", ""))[1] == name:
        return False
    return name != meta.get("terrarium_name") and name not in (meta.get("agents") or ())


def title_in_meta(meta: Mapping[str, Any]) -> str:
    """The name of a session where it is its title, which goes before what was said in it.

    That is one a person gave it, or the one it has since it was split off. Any other is
    KT's: that of its creature or recipe, or one lent by its team.
    """
    name = str(meta.get("name") or "")
    made = (meta.get(SPLIT_NAME_KEY) or ("", ""))[1]
    return name if name == made or is_chosen(meta) else ""


def write_name(meta: Any, name: str, *, chosen: bool) -> None:
    """Call a session ``name`` in its metadata, and say who does."""
    meta["name"] = name
    meta[NAME_BY_KEY] = [name, "user" if chosen else "kt"]


def name_that_stays(sides: Sequence[Named], into: str = "") -> Named:
    """The session whose name all of ``sides`` have once they are one.

    A name a person chose goes before one KT made. Then comes the session
    ``into``, which the others join; without it the largest, then the oldest.
    """
    pool = [side for side in sides if side.chosen] or list(sides)
    return min(
        pool, key=lambda side: (side.graph_id != into, -side.size, side.created or "~")
    )


__all__ = [
    "LENT_NAME_KEY",
    "NAME_BY_KEY",
    "NAME_KEYS",
    "Named",
    "is_chosen",
    "name_that_stays",
    "title_in_meta",
    "write_name",
]
