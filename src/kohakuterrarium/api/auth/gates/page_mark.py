"""The mark of a request that a paired page of another website has sent.

Only the check of such pages sets it, in the ASGI scope, where nothing that arrives over
the network can put an entry.
"""

from dataclasses import dataclass

from starlette.types import Scope

PAGE_SCOPE_KEY = "kohakuterrarium.page"


@dataclass(frozen=True)
class PairedPage:
    """A website that was allowed here, in one browser."""

    id: str
    name: str
    origin: str


def page_of(scope: Scope) -> PairedPage | None:
    """The paired page a request came from; None for every other caller."""
    return scope.get(PAGE_SCOPE_KEY)


__all__ = ["PAGE_SCOPE_KEY", "PairedPage", "page_of"]
