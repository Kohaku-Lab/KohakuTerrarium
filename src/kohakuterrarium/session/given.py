"""The mark of a saved session, or of a pearl, that another person gave a copy of."""

import time
from collections.abc import Iterable, Mapping
from typing import Any, Literal

GIVEN_KEY = "given"
# In an event of the user: the name of who they were, when that is not the reader.
WRITTEN_BY = "written_by"

Kind = Literal["session", "pearl"]


def given_by(
    name: str,
    kind: Kind,
    names: Iterable[str] = (),
    turns: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """The mark of a copy from ``name``.

    A file with a ``pearl`` holds nothing else and is no session of a list. ``names``
    are the sessions whose artifacts the copy has itself, as its addresses name them.
    ``turns`` says for each creature up to which ``turn`` its user was somebody else, and
    ``by`` whom that one is.
    """
    return {
        "kind": kind,
        "by": name,
        "at": time.time(),
        "names": sorted(set(names)),
        "turns": dict(turns or {}),
    }


def given_in(meta: Mapping[str, Any]) -> dict[str, Any]:
    """The mark in the metadata of a session; empty for one that nobody gave."""
    mark = meta.get(GIVEN_KEY)
    return dict(mark) if isinstance(mark, dict) else {}


def asked_by(mark: Mapping[str, Any], creature: str, turn: int) -> str:
    """Who else was the user of ``turn`` with ``creature``; empty for the reader."""
    last = (mark.get("turns") or {}).get(creature)
    if not isinstance(last, Mapping) or turn > last["turn"]:
        return ""
    return last["by"]


def is_only_a_pearl(row: Mapping[str, Any]) -> bool:
    """Whether metadata, or a row of a list, is that of a pearl somebody gave."""
    return given_in(row).get("kind") == "pearl"


__all__ = [
    "GIVEN_KEY",
    "WRITTEN_BY",
    "asked_by",
    "given_by",
    "given_in",
    "is_only_a_pearl",
]
