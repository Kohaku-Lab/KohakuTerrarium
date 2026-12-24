"""Providers that refuse a request because its messages bring tools."""

from kohakuterrarium.llm.recovery.errors import ErrorClass, names_passing_fault
from kohakuterrarium.utils.deferred import deferred

refusal_kind = deferred("kohakuterrarium.llm.recovery.refusal:refusal_kind")

# Statuses of a request the server read and does not accept as it is.
REFUSED_STATUSES = frozenset({400, 403, 404, 422})
# Refusals that name another reason: the account or what was said.
_OTHER_REASONS = frozenset(
    {"key", "sign_in", "expired", "credit", "limit", "region", "content"}
)

# Kind of provider, address and model, for as long as this process runs.
_refused: set[tuple[str, str, str]] = set()


class AddedToolsRefused(Exception):
    """The request has to go again with its added tools in the tool list."""


def may_refuse_added_tools(exc: BaseException, cls: ErrorClass) -> bool:
    """Whether ``exc`` can come from added tools: a refusal with no other known reason."""
    if cls in (ErrorClass.USER_ERROR, ErrorClass.UNKNOWN):
        return (
            getattr(exc, "status_code", None) in REFUSED_STATUSES
            and refusal_kind(exc) not in _OTHER_REASONS
        )
    # An error event of a WebSocket often names no status.
    return (
        cls is ErrorClass.TRANSIENT
        and getattr(exc, "status_code", None) is None
        and getattr(exc, "reported", False) is True
        and not getattr(exc, "output_started", False)
        and not getattr(exc, "retire_connection", False)
        and not names_passing_fault(exc)
    )


def remember_refusal(provider: tuple[str, str, str]) -> None:
    """Send ``provider`` no more added tools in this process."""
    _refused.add(provider)


def has_refused(provider: tuple[str, str, str]) -> bool:
    """Whether ``provider`` refused added tools in this process."""
    return provider in _refused
