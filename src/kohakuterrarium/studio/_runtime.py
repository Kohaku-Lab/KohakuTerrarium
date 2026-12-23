"""Find the engine of this computer behind what a caller holds.

Studio receives a :class:`TerrariumService`, and some callers pass a raw
:class:`Terrarium`. The service of a server reaches many nodes; code that works on
an engine gets the one of this computer from here.
"""

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import (
    LocalTerrariumService,
    TerrariumService,
)


def as_engine(runtime) -> Terrarium:
    """Return an engine from either a service or a legacy raw engine.

    ``TerrariumService`` is runtime-checkable, so service detection is
    structural. Raw engines lack the complete protocol surface and pass through
    unchanged.
    """
    if isinstance(runtime, TerrariumService):
        return runtime.engine
    return runtime


def host_engine_or_none(runtime) -> Terrarium | None:
    """Return the engine of this computer when there is one.

    Call :func:`as_engine` instead when its absence must remain an error.
    """
    here = local_service(runtime)
    return None if here is None else here.engine


def local_service(runtime) -> LocalTerrariumService | None:
    """The service whose engine runs in this process, for code in ``studio/node``.

    ``None`` when the service only reaches other nodes; a raw engine gets a service.
    """
    if hasattr(runtime, "connected_nodes"):
        return getattr(runtime, "local", None)
    if isinstance(runtime, TerrariumService):
        return runtime
    return LocalTerrariumService(runtime)


__all__ = ["as_engine", "host_engine_or_none", "local_service"]
