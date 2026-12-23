"""Carry the limits of a caller to the creatures it starts, also on another machine.

The API server says with :func:`acting_as` for whom a request runs. A start or a
resume sent to another machine then goes out as a ``limited.`` request that names the
caller's rights, and :func:`received` puts them in force there. A machine that does
not know such requests refuses them instead of starting a creature without limits.
"""

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.utils.limits import Limits, under

_PREFIX = "limited."
_CALLER = "caller"
_asking: ContextVar[Callable[[], CommandAuthority] | None] = ContextVar(
    "limited_caller", default=None
)


@contextmanager
def acting_as(
    authority: Callable[[], CommandAuthority], limits: Limits
) -> Iterator[None]:
    """Run what is inside for a caller whose creatures are limited."""
    token = _asking.set(authority)
    try:
        with under(limits):
            yield
    finally:
        _asking.reset(token)


def addressed(
    node: str, type_: str, body: Mapping[str, Any]
) -> tuple[str, dict[str, Any]]:
    """A request that makes creatures on ``node``, with the limits of its caller."""
    authority = _asking.get()
    if authority is None:
        return type_, dict(body)
    return _PREFIX + type_, {**body, _CALLER: authority().to_body(node)}


def require_limits_known(node: str, type_: str, answer: Any) -> None:
    """Raise when ``node`` is too old to start a creature with limits."""
    error = answer.get("error") if isinstance(answer, Mapping) else None
    if (
        type_.startswith(_PREFIX)
        and isinstance(error, Mapping)
        and error.get("kind") == "unknown_type"
    ):
        raise ConflictError(
            f"Update KohakuTerrarium on {node}: this version cannot limit creatures"
        )


@contextmanager
def received(type_: str, body: Mapping[str, Any]) -> Iterator[str]:
    """Put the limits of an arriving request in force; gives its type without them."""
    if not type_.startswith(_PREFIX):
        yield type_
        return
    folders = CommandAuthority.from_body(body[_CALLER]).open_here
    if folders is None:
        raise ValueError("a limited request names no folders")
    # The host put the recipe there for this request.
    recipe = [Path(body["recipe_path"]).parent] if body.get("recipe_path") else []
    with under(Limits(lambda: folders.scope(readable=recipe))):
        yield type_.removeprefix(_PREFIX)


__all__ = ["acting_as", "addressed", "received", "require_limits_known"]
