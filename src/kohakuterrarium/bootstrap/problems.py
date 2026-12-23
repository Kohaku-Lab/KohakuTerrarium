"""What becomes of a config entry that cannot be used."""

from typing import Any

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def config_problem(
    strict: bool,
    message: str,
    *,
    cause: BaseException | None = None,
    **log_fields: Any,
) -> None:
    """Raise :class:`ConfigError` in strict mode; otherwise log a warning."""
    if strict:
        raise ConfigError(message) from cause
    logger.warning(message, **log_fields)
