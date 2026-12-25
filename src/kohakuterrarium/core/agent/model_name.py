"""Find the canonical name of the model an agent asks for."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    resolve_controller_llm,
)
from kohakuterrarium.utils.file.look import once

# Agents that the surrounding block has found to have no model.
_nameless: ContextVar[frozenset[int]] = ContextVar(
    "agents_without_model", default=frozenset()
)


def find_model_name(request: dict[str, Any]) -> str:
    """The ``provider/name[@variations]`` that ``request`` resolves to (blocking).

    Empty when it names no known model and there is no default one.
    """
    return once(("model name", repr(request)), lambda: _look_up(request))


def _look_up(request: dict[str, Any]) -> str:
    profile = resolve_controller_llm(request, request.get("picked"))
    return "" if profile is None else profile_to_identifier(profile)


def known_nameless(agent: Any) -> bool:
    """Whether the surrounding :func:`nameless` block names ``agent``."""
    return id(agent) in _nameless.get()


@contextmanager
def nameless(agents: Iterable[Any]) -> Iterator[None]:
    """Inside the block ``agents`` are not looked up again: they have no model."""
    token = _nameless.set(_nameless.get() | {id(agent) for agent in agents})
    try:
        yield
    finally:
        _nameless.reset(token)


__all__ = ["find_model_name", "known_nameless", "nameless"]
