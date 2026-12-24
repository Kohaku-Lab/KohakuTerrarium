"""KT's own set of looks."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

LOOKS = Path(__file__).parent / "looks.json"


@dataclass(frozen=True)
class Look:
    """One look of the set.

    ``like`` names those it is mistaken for when small; one that is not
    ``given`` is only there for who chooses it.
    """

    id: str
    like: frozenset[str]
    given: bool = True


@cache
def own_looks() -> dict[str, Look]:
    """KT's own looks by id, in order of their ids (blocking on the first call)."""
    said = json.loads(LOOKS.read_text(encoding="utf-8"))
    return {
        name: Look(name, frozenset(one.get("like", ())), one.get("given", True))
        for name, one in sorted(said.items())
    }


__all__ = ["LOOKS", "Look", "own_looks"]
