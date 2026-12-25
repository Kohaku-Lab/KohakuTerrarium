"""Times as KT writes them."""

from datetime import datetime, timezone
from typing import Any


def moment(value: Any) -> float | None:
    """An ISO time as seconds since 1970, one without a zone as UTC; ``None`` for no time."""
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp()


__all__ = ["moment"]
