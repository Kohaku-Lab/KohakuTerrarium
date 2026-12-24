"""One change of a note, and the note a series of changes leaves."""

import re
import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

# Notes are the entries of a creature's memory. The web shows ``memory.title``.
TOOL_NAME = "memory"
FORMER_TOOL_NAME = "scratchpad"  # with its own arguments, for old configurations

CHANGED_EVENT = "memory_changed"
SEEN_EVENT = "memory_seen"

SESSION = "session"
KEPT = "kept"  # a file in the KT folder, there for later sessions
TEAM = "team"  # shared by all creatures of a graph

CREATURE = "creature"
USER = "user"
CODE = "code"
EARLIER = "earlier"  # taken over from a scratchpad saved before notes existed
OUTSIDE = "outside"  # the file of a kept note, edited by hand

MAX_NAME_CHARS = 200
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

Pair = tuple[int, int]


def check_name(name: Any) -> str:
    """Return ``name`` trimmed; raises ``ValueError`` when no note can have it."""
    text = name.strip() if isinstance(name, str) else ""
    if not text:
        raise ValueError("A note needs a name, such as plan")
    if len(text) > MAX_NAME_CHARS or _CONTROL_RE.search(text):
        raise ValueError(
            f"A note name is one line of at most {MAX_NAME_CHARS} characters"
        )
    if is_reserved_name(text):
        raise ValueError("Names of the form __name__ are kept for the framework")
    return text


def is_reserved_name(name: str) -> bool:
    """Whether a name belongs to the framework."""
    return name.startswith("__") and name.endswith("__")


def subagent_author(name: str) -> str:
    """Who a change is attributed to when the sub-agent ``name`` made it."""
    return f"subagent:{name}"


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass(frozen=True, slots=True)
class NoteChange:
    """One write or deletion. Without ``pair`` it counts on every branch."""

    name: str
    text: str | None  # None deletes the note
    by: str
    pair: Pair | None = None
    where: str = SESSION
    secret: str = ""  # "masked" or "maybe", see utils.secrets
    after_web: bool = False
    at: float = field(default_factory=time.time)
    id: str = field(default_factory=_new_id)
    follows: str = ""  # of a team note: id of the change this one replaced
    edited: bool = False  # a part was replaced, the rest is as old as it was
    written: float = 0.0  # of an edited team or kept note: when it was written whole

    def payload(self) -> dict[str, Any]:
        """The fields of the session event that records this change."""
        more: dict[str, Any] = {"follows": self.follows} if self.follows else {}
        if self.edited:
            more["edited"] = True
        if self.written:
            more["written"] = self.written
        return {
            "note": self.name,
            "action": "delete" if self.text is None else "write",
            "text": self.text,
            "by": self.by,
            "where": self.where,
            "secret": self.secret,
            "after_web": self.after_web,
            "change_id": self.id,
            **more,
        }

    @classmethod
    def from_event(cls, event: Mapping[str, Any]) -> "NoteChange | None":
        """The change a recorded event describes, or None when it is unreadable."""
        name, text = event.get("note"), event.get("text")
        if not isinstance(name, str) or not (text is None or isinstance(text, str)):
            return None
        return cls(
            name=name,
            text=text,
            by=str(event.get("by") or CREATURE),
            pair=event_pair(event),
            where=str(event.get("where") or SESSION),
            secret=str(event.get("secret") or ""),
            after_web=bool(event.get("after_web")),
            at=float(event.get("ts") or 0.0),
            id=str(event.get("change_id") or event.get("event_id") or _new_id()),
            follows=str(event.get("follows") or ""),
            edited=bool(event.get("edited")),
            written=float(event.get("written") or 0.0),
        )

    def to_dict(self) -> dict[str, Any]:
        """The note as clients show it."""
        return {
            "name": self.name,
            "text": self.text or "",
            "where": self.where,
            "by": self.by,
            "at": self.at,
            "secret": self.secret,
            "after_web": self.after_web,
            "change_id": self.id,
        }


def event_pair(event: Mapping[str, Any]) -> Pair | None:
    """The turn and branch an event is filed under, if any."""
    turn, branch = event.get("turn_index"), event.get("branch_id")
    if type(turn) is int and type(branch) is int and turn > 0 and branch > 0:
        return turn, branch
    return None
