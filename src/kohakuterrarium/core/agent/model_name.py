"""Find the canonical name of the model an agent asks for."""

from typing import Any

from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    resolve_controller_llm,
)


def find_model_name(request: dict[str, Any]) -> str:
    """The ``provider/name[@variations]`` that ``request`` resolves to (blocking).

    Empty when it names no known model and there is no default one.
    """
    profile = resolve_controller_llm(request)
    return "" if profile is None else profile_to_identifier(profile)


__all__ = ["find_model_name"]
