"""The operations and streams a node offers, by name.

A handler takes the :class:`LocalTerrariumService` of its node first and plain
keyword arguments after it. Arguments, answers and frames are plain data
(``bytes`` only as a direct value of a dict), so a call reads the same on this
machine and over a link.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.errors import KTError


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


def operation(name: str) -> NodeOperation:
    found = _operations.get(name)
    if found is None:
        raise NodeOperationError(f"this node has no operation {name!r}")
    return found


def stream_handler(name: str) -> Callable[..., Awaitable[None]]:
    found = _streams.get(name)
    if found is None:
        raise NodeOperationError(f"this node has no stream {name!r}")
    return found


def operation_names() -> list[str]:
    return sorted(_operations)


def stream_names() -> list[str]:
    return sorted(_streams)


__all__ = [
    "NodeOperation",
    "NodeOperationError",
    "node_op",
    "node_stream",
    "operation",
    "operation_names",
    "stream_handler",
    "stream_names",
]
