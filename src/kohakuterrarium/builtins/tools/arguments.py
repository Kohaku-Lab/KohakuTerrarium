"""Read tool arguments the way models and text formats write them."""

from typing import Any

_TRUE = {"true", "1", "yes", "y", "on"}
_FALSE = {"false", "0", "no", "n", "off", ""}


class ArgumentError(ValueError):
    """A tool argument is missing or malformed; the message names it and the fix."""


def text_arg(args: dict[str, Any], name: str) -> str | None:
    """A stripped non-empty string argument, or ``None`` when absent or blank."""
    value = args.get(name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ArgumentError(f"{name} must be a string")
    return value.strip() or None


def bool_arg(args: dict[str, Any], name: str, default: bool = False) -> bool:
    """A boolean argument; text formats may send ``"true"`` / ``"false"``."""
    return bool_value(args.get(name), name, default)


def bool_value(value: Any, name: str, default: bool = False) -> bool:
    """:func:`bool_arg` for a value the tool has already read."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in _TRUE | _FALSE:
        return value.strip().lower() in _TRUE
    raise ArgumentError(f"{name} must be true or false")


def int_arg(args: dict[str, Any], name: str, *, minimum: int = 1) -> int | None:
    """A whole-number argument of at least ``minimum``; text formats may send digits."""
    value = args.get(name)
    if value is None or value == "":
        return None
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ArgumentError(f"{name} must be a whole number of at least {minimum}")
    return value
