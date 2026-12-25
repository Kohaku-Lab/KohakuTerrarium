"""Calls that stay inside what the user ordered: the gate does not ask about them.

Whoever starts a session may register a judge in its environment, under
:data:`ORDERED`. It gets the tool, the arguments and the context of a call.
"""

from collections.abc import Callable
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

ORDERED = "permgate.ordered"
Judge = Callable[[Any, dict[str, Any], Any], bool]


def is_ordered(tool: Any, args: dict[str, Any] | None, context: Any) -> bool:
    """Whether the judge of the session says that the user ordered this call."""
    environment = getattr(context, "environment", None)
    judge: Judge | None = environment.get(ORDERED) if environment is not None else None
    if judge is None or args is None:
        return False
    try:
        return judge(tool, args, context) is True
    except Exception as e:
        logger.warning("Nobody can tell whether a call was ordered", error=str(e))
        return False


__all__ = ["ORDERED", "Judge", "is_ordered"]
