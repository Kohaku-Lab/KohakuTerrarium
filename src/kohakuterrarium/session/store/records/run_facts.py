"""How a run of a sub-agent is named in a session, and what its metadata says of its rows."""

from typing import Any, NamedTuple

# What the user said to a run and its model has not read, in the metadata of the run.
UNREAD = "unread"
# How many messages at the start of a run are those of its creature.
INHERITED_COUNT = "inherited_message_count"
# Who wrote a message with the role ``user`` in a run, in its metadata; without it that
# is not known.
WRITER = "writer"
BY_CREATURE, BY_USER, BY_KT = "creature", "user", "kt"


class RunKey(NamedTuple):
    """What names one run in a session."""

    parent: str
    name: str
    run: int

    @property
    def prefix(self) -> str:
        """What the keys of its rows begin with."""
        return f"{self.parent}:{self.name}:{self.run}"


def line_of(meta: Any) -> str:
    """The name of the rows with what was said in the run that ``meta`` describes.

    It is that of its job, which stays when the run gets another number or parent.
    """
    if not isinstance(meta, dict):
        return ""
    return str(meta.get("line") or meta.get("job_id") or "")


def with_line(meta: dict, line: str) -> dict:
    """``meta`` of a run whose rows have the name ``line``."""
    rest = {key: value for key, value in meta.items() if key != "line"}
    return rest if line_of(rest) == line else {**rest, "line": line}


__all__ = [
    "BY_CREATURE",
    "BY_KT",
    "BY_USER",
    "INHERITED_COUNT",
    "UNREAD",
    "WRITER",
    "RunKey",
    "line_of",
    "with_line",
]
