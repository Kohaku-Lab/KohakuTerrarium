"""The mark of a request that the entrance for outside devices has let in.

The entrance puts a :class:`PairedDevice` into the ASGI scope. Nothing that arrives
over the network can set a scope entry, so the mark can be trusted by the checks that
would otherwise ask for a launch cookie or a host token.
"""

from dataclasses import dataclass

from starlette.types import Scope

ENTRANCE_SCOPE_KEY = "kohakuterrarium.entrance"


@dataclass(frozen=True)
class PairedDevice:
    """A phone or computer that was allowed on this computer, and the address by which
    the request came."""

    id: str
    name: str
    address: str = ""


def device_of(scope: Scope) -> PairedDevice | None:
    """The paired device a request came from; None for one of KT's own port."""
    return scope.get(ENTRANCE_SCOPE_KEY)


__all__ = ["ENTRANCE_SCOPE_KEY", "PairedDevice", "device_of"]
