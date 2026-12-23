"""Carry the limits of a caller to the creatures it starts, also on another machine.

The API server says with :func:`acting_as` for whom a request runs. A start, a
resume or a node call sent to another machine then goes out as a ``limited.`` request
that names the caller's rights, and :func:`received` puts them in force there. A machine that does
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
    with _asked_by(authority), under(limits):
        yield


@contextmanager
def _asked_by(authority: Callable[[], CommandAuthority]) -> Iterator[None]:
    token = _asking.set(authority)
    try:
        yield
    finally:
        _asking.reset(token)


@contextmanager
def typing_as(authority: CommandAuthority) -> Iterator[None]:
    """Let the streams opened inside know where a limited ``authority`` may work."""
    if authority.folders is None:
        yield
        return
    with _asked_by(lambda: authority):
        yield


def rights_here(
    principal: str = CommandAuthority.principal, is_operator: bool = False
) -> CommandAuthority:
    """The rights of this name, held to the folders of the caller in force."""
    authority = _asking.get()
    folders = authority().folders if authority is not None else None
    return CommandAuthority(principal, is_operator, folders)


def addressed(
    node: str, type_: str, body: Mapping[str, Any]
) -> tuple[str, dict[str, Any]]:
    """A request to ``node`` with the limits of its caller."""
    authority = _asking.get()
    if authority is None:
        return type_, dict(body)
    return _PREFIX + type_, {**body, _CALLER: authority().to_body(node)}


def unlimited_type(type_: str) -> str:
    """The type of a request, whoever sends it."""
    return type_.removeprefix(_PREFIX)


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
    caller = CommandAuthority.from_body(body[_CALLER])
    folders = caller.open_here
    if folders is None:
        raise ValueError("a limited request names no folders")
    # What the host put there for this request: a recipe, or a creature's folder.
    sent = [Path(body["recipe_path"]).parent] if body.get("recipe_path") else []
    sent += [Path(body["deployed"])] if body.get("deployed") else []
    limits = Limits(lambda: folders.scope(readable=sent), caller.principal)
    with acting_as(lambda: caller, limits):
        yield unlimited_type(type_)


def without_caller(body: Mapping[str, Any]) -> dict[str, Any]:
    """The body of a request as its sender wrote it."""
    return {key: value for key, value in body.items() if key != _CALLER}


__all__ = [
    "acting_as",
    "addressed",
    "received",
    "require_limits_known",
    "rights_here",
    "typing_as",
    "unlimited_type",
    "without_caller",
]
