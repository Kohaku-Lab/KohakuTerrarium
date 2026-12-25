"""KT's own set of looks."""

import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

LOOKS = Path(__file__).parent / "looks.json"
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
            tuple((act, about["means"]) for act, about in one["acts"].items()),
        )
        for name, one in sorted(said.items())
    }


def named(look: Any) -> str:
    """The id of the look that ``look`` names, empty when there is none of that name.

    One a user has made counts by the form of its id: only the server of the account
    knows which there are.
    """
    if not isinstance(look, str):
        return ""
    wanted = "-".join(look.casefold().split())
    return wanted if wanted in own_looks() or MADE_ID.fullmatch(wanted) else ""


__all__ = ["LOOKS", "MADE", "MADE_ID", "Look", "named", "own_looks"]
