"""KT's own set of looks."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.wording.language import system_language

LOOKS = Path(__file__).parent / "looks.json"
SMALL = Path(__file__).parent / "small"
# How the ids of looks begin that a user has made; none of KT's own begins so.
MADE = "own-"
MADE_ID = re.compile(rf"{MADE}[a-z0-9]+(-[a-z0-9]+)*")


@dataclass(frozen=True)
class Look:
    """One look of the set.

    ``like`` names those it is mistaken for when small; one that is not
    ``given`` is only there for who chooses it.
    """

    id: str
    like: frozenset[str]
    given: bool = True
    # what it is called, by language
    names: Mapping[str, str] = field(default_factory=dict, compare=False)
    # What a Gems may have it do, by name, in words.
    acts: tuple[tuple[str, str], ...] = ()


@cache
def own_looks() -> dict[str, Look]:
    """KT's own looks by id, in order of their ids (blocking on the first call)."""
    said = json.loads(LOOKS.read_text(encoding="utf-8"))
    return {
        name: Look(
            name,
            frozenset(one.get("like", ())),
            one.get("given", True),
            one["name"],
            tuple((act, about["means"]) for act, about in one["acts"].items()),
        )
        for name, one in sorted(said.items())
    }


def look_names() -> dict[str, str]:
    """What KT's own looks are called in the language of the user, by id."""
    language = system_language()
    return {
        name: look.names.get(language) or look.names["en"]
        for name, look in own_looks().items()
    }


def small_picture(look: str) -> Path | None:
    """The picture of one of KT's own for a terminal."""
    return SMALL / f"{look}.webp" if look in own_looks() else None


def named(look: Any) -> str:
    """The id of the look that ``look`` names, empty when there is none of that name.

    One a user has made counts by the form of its id: only the server of the account
    knows which there are.
    """
    if not isinstance(look, str):
        return ""
    wanted = "-".join(look.casefold().split())
    return wanted if wanted in own_looks() or MADE_ID.fullmatch(wanted) else ""


__all__ = [
    "LOOKS",
    "MADE",
    "MADE_ID",
    "Look",
    "look_names",
    "named",
    "own_looks",
    "small_picture",
]
