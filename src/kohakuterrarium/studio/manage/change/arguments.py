"""Read the ``args`` of an action."""

from typing import Any

from kohakuterrarium.errors import InvalidRequestError


def text_of(args: dict[str, Any], name: str, *, required: bool = True) -> str:
    """The argument ``name`` as text."""
    value = str(args.get(name) or "").strip()
    if required and not value:
        raise InvalidRequestError(f"This action needs args.{name}")
    return value


__all__ = ["text_of"]
