"""The operations and streams a node offers, by name.

A handler takes the :class:`LocalTerrariumService` of its node first and plain
keyword arguments after it. Arguments, answers and frames are plain data
(``bytes`` only as a direct value of a dict), so a call reads the same on this
machine and over a link.
"""

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.utils.deferred import import_module


class NodeOperationError(KTError, LookupError):
    """The node has no operation or stream of that name."""


@dataclass(frozen=True)
class NodeOperation:
    """One named operation; a ``job`` gets ``progress`` and may take long."""

    name: str
    run: Callable[..., Awaitable[Any]]
    job: bool = False


_operations: dict[str, NodeOperation] = {}
_streams: dict[str, Callable[..., Awaitable[None]]] = {}
# The module that defines an operation or stream which is not loaded yet, by name.
_later_operations: dict[str, str] = {}
_later_streams: dict[str, str] = {}
# The operations of which the last answer is shown while their node is held up.
_lasting: set[str] = set()


def _origin(handler: Callable[..., Any]) -> tuple[str, str]:
    return handler.__module__, handler.__qualname__


def node_op(name: str, *, job: bool = False) -> Callable[[Callable], Callable]:
    """Offer an async function as the operation ``name``."""

    def register(run: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
        known = _operations.get(name)
        if known is not None and _origin(known.run) != _origin(run):
            raise ValueError(f"node operation {name!r} is already defined")
        _operations[name] = NodeOperation(name, run, job)
        return run

    return register


def node_stream(name: str) -> Callable[[Callable], Callable]:
    """Offer an async function ``(service, port, **args)`` as the stream ``name``."""

    def register(run: Callable[..., Awaitable[None]]) -> Callable[..., Awaitable[None]]:
        known = _streams.get(name)
        if known is not None and _origin(known) != _origin(run):
            raise ValueError(f"node stream {name!r} is already defined")
        _streams[name] = run
        return run

    return register


def offer_later(
    module: str, *, operations: Iterable[str] = (), streams: Iterable[str] = ()
) -> None:
    """Offer what ``module`` defines; it is imported when one of the names is asked."""
    _later_operations.update(dict.fromkeys(operations, module))
    _later_streams.update(dict.fromkeys(streams, module))


def let_last(*names: str) -> None:
    """Have the last answer of these stand while the node process is held up.

    They change nothing, and one node answers the same question alike whoever asks.
    """
    _lasting.update(names)


def is_lasting(name: str) -> bool:
    return name in _lasting


def operation(name: str) -> NodeOperation:
    if name not in _operations and name in _later_operations:
        import_module(_later_operations[name])
    found = _operations.get(name)
    if found is None:
        raise NodeOperationError(f"this node has no operation {name!r}")
    return found


def stream_handler(name: str) -> Callable[..., Awaitable[None]]:
    if name not in _streams and name in _later_streams:
        import_module(_later_streams[name])
    found = _streams.get(name)
    if found is None:
        raise NodeOperationError(f"this node has no stream {name!r}")
    return found


def operation_names() -> list[str]:
    return sorted({*_operations, *_later_operations})


def stream_names() -> list[str]:
    return sorted({*_streams, *_later_streams})


__all__ = [
    "NodeOperation",
    "NodeOperationError",
    "is_lasting",
    "let_last",
    "node_op",
    "node_stream",
    "offer_later",
    "operation",
    "operation_names",
    "stream_handler",
    "stream_names",
]
