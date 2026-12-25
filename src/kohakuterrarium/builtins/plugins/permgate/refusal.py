"""What a tool call that was not allowed ends with, and how to read it back."""

from kohakuterrarium.utils.wording.template import values_of

_BLOCKED = "permgate: tool {tool} blocked by user ({action})."
_UNANSWERED = "permgate: no response for {tool} within {limit} — denied."
_NOBODY = "permgate: {tool} did not run, because {reason}"

DENIED, CLOSED, UNANSWERED = "denied", "closed", "unanswered"


def blocked(tool: str, action: str) -> str:
    return _BLOCKED.format(tool=tool, action=action)


def unanswered(tool: str, limit: str) -> str:
    return _UNANSWERED.format(tool=tool, limit=limit)


def nobody_here(tool: str, reason: str) -> str:
    return _NOBODY.format(tool=tool, reason=reason)


def read(error: str) -> tuple[str, str] | None:
    """The kind of refusal that ``error`` tells and the tool, or None for other errors."""
    error = error.strip().removeprefix("ERROR: ")
    if found := values_of(_BLOCKED, error):
        return (DENIED if found["action"] == "deny" else CLOSED), found["tool"]
    found = values_of(_UNANSWERED, error) or values_of(_NOBODY, error)
    return (UNANSWERED, found["tool"]) if found else None


__all__ = [
    "CLOSED",
    "DENIED",
    "UNANSWERED",
    "blocked",
    "nobody_here",
    "read",
    "unanswered",
]
