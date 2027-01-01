"""The copy that a host keeps of a session on a worker: what the worker knows is known here.

The worker tells it with the metadata, and the host seals it in its copy. So the session
stays the user's own when that worker is away.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.own.parts import OWN_PARTS, owner_of, sealed_in, seals_with
from kohakuterrarium.session.own.seals import whose

# Beside the metadata a worker sends: the fingerprints of the parts that it knows.
KNOWN_KEY = "known_parts"
# In it: those known for every user, and those only for one with limits.
_KINDS = (("everyone", False), ("limited", True))


def known_to_tell(
    meta: Mapping[str, Any], path: str | Path
) -> dict[str, dict[str, list[str]]]:
    """What this KT knows of the session at ``path`` with ``meta``, for its host."""
    known = _known(meta.get(OWN_PARTS), whose(path))
    return {KNOWN_KEY: {kind: sorted(parts) for kind, parts in known.items()}}


def sealed_here(store: Any, told: Mapping[str, Any], known: Any) -> dict[str, Any]:
    """The seals for the copy ``store``, whose worker told ``told`` and ``known``.

    Empty when it told nothing of them. What was known here before stays so.
    """
    if OWN_PARTS not in told and known is None:
        return {}
    before, owner = store.meta.get(OWN_PARTS), owner_of(store)
    said = told.get(OWN_PARTS, before)
    if not isinstance(said, Mapping):
        return {}
    known = known if isinstance(known, Mapping) else {}
    here = _known(before, owner)
    for kind, limited in _KINDS:
        parts = here[kind].union(known.get(kind) or ()).intersection(said)
        said = seals_with(said, sorted(parts), owner=owner, limited=limited) or said
    return {OWN_PARTS: dict(said)}


def _known(said: Any, owner: str) -> dict[str, set[str]]:
    free = sealed_in(said, owner)
    return {"everyone": free, "limited": sealed_in(said, owner, limited=True) - free}


__all__ = ["KNOWN_KEY", "known_to_tell", "sealed_here"]
