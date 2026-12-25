"""The mark of a saved session, or of a pearl, that another person gave a copy of."""

import time
from collections.abc import Iterable, Mapping
from typing import Any, Literal

GIVEN_KEY = "given"
# In a recorded event: the person who said or did it, when that is not the user.
SAID_BY = "said_by"

Kind = Literal["session", "pearl"]


def given_by(
    name: str,
    kind: Kind,
    names: Iterable[str] = (),
    last_said: tuple[int, str] | None = None,
) -> dict[str, Any]:
    """The mark of a copy from ``name``.

    A file with a ``pearl`` holds nothing else and is no session of a list. ``names``
    are the sessions whose artifacts the copy has itself, as its addresses name them.
    ``last_said`` is the last turn of its first creature that a person began, and who.
    """
    mark = {"kind": kind, "by": name, "at": time.time(), "names": sorted(set(names))}
    if last_said is not None:
        mark["last_said"] = {"turn": last_said[0], "by": last_said[1]}
    return mark


def given_in(meta: Mapping[str, Any]) -> dict[str, Any]:
    """The mark in the metadata of a session; empty for one that nobody gave."""
    mark = meta.get(GIVEN_KEY)
    return dict(mark) if isinstance(mark, dict) else {}


def is_only_a_pearl(row: Mapping[str, Any]) -> bool:
    """Whether metadata, or a row of a list, is that of a pearl somebody gave."""
    return given_in(row).get("kind") == "pearl"


__all__ = ["GIVEN_KEY", "SAID_BY", "given_by", "given_in", "is_only_a_pearl"]
