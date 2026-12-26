"""What a creature may not do on a host that it shares with other people.

:class:`Limits` names the folders its files must lie in. A limited creature also
starts no program and runs no code of its own: :func:`runs_code` tells which tools,
plugins, triggers and other parts that leaves out. Whoever builds creatures puts the
limits in force with :func:`under`; every part of a creature takes them from there.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.errors import ClosedPathError
from kohakuterrarium.utils.async_utils import Setting
from kohakuterrarium.utils.file.scope import Access, FolderScope, Refusal

_T = TypeVar("_T")
_OWN_CODE = "kohakuterrarium."


class Limits:
    """The limits of one account's creatures, shared by all of them.

    :meth:`follow` and :meth:`forget` change the folders for the creatures that run
    already.
    """

    def __init__(self, folders: Callable[[], FolderScope]) -> None:
        self._folders = folders
        self._scope: FolderScope | None = None

    @property
    def scope(self) -> FolderScope:
        if self._scope is None:
            self._scope = self._folders()
        return self._scope

    def follow(self, newer: "Limits") -> None:
        """Take over the folders of ``newer``."""
        self._folders, self._scope = newer._folders, newer._scope

    def forget(self) -> None:
        """Ask for the folders anew the next time one is needed."""
        self._scope = None

    def refusal(
        self, path: str | Path, access: Access = "read", *, base: Path | None = None
    ) -> Refusal:
        """Why ``path`` is closed, empty when it is open."""
        return self.scope.refusal(path, access, base=base)


_in_force: ContextVar[Limits | None] = ContextVar("creature_limits", default=None)


def current_limits() -> Limits | None:
    """The limits in force here; ``None`` for a creature without any."""
    return _in_force.get()


@contextmanager
def under(limits: Limits | None) -> Iterator[None]:
    """Put ``limits`` in force for what is built inside; ``None`` changes nothing."""
    if limits is None:
        yield
        return
    token = _in_force.set(limits)
    try:
        yield
    finally:
        _in_force.reset(token)


def in_force(limits: Limits | None) -> tuple[Setting, ...]:
    """What :func:`under` sets, which is nothing for ``None``."""
    return () if limits is None else ((_in_force, limits),)


def keeping_limits(call: Callable[..., _T]) -> Callable[..., _T]:
    """``call`` for a thread that knows nothing of its caller: under the limits here."""
    limits = current_limits()

    def limited(*args: Any, **kwargs: Any) -> _T:
        with under(limits):
            return call(*args, **kwargs)

    return limited


def limits_of(source: Any) -> Limits | None:
    """The limits of the creature behind an agent, a creature or a tool context."""
    agent = getattr(source, "agent", None) or source
    limits = getattr(agent, "limits", None)
    return limits if isinstance(limits, Limits) else None


def is_open(path: str | Path) -> bool:
    """Whether a file may be read under the limits in force."""
    limits = current_limits()
    return limits is None or not limits.refusal(path)


def require_open(path: str | Path) -> None:
    """Raise :class:`ClosedPathError` unless :func:`is_open`."""
    if not is_open(path):
        raise ClosedPathError(f"Your account cannot use this file: {path}")


def runs_code(part: Any) -> bool:
    """Whether a tool, plugin or other part starts programs or runs code.

    ``part`` is a class or an instance. Its ``runs_code`` attribute answers; without
    an answer only the parts of KohakuTerrarium itself are known to be harmless.
    """
    declared = getattr(part, "runs_code", True)
    if declared is not None:
        return bool(declared)
    cls = part if isinstance(part, type) else type(part)
    return not cls.__module__.startswith(_OWN_CODE)


__all__ = [
    "Limits",
    "current_limits",
    "is_open",
    "keeping_limits",
    "limits_of",
    "require_open",
    "runs_code",
    "under",
]
