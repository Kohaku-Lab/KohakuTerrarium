"""What of a session file this KT may use: what it ran itself, was allowed, or has.

A file says of each part that its KT ran how that KT sealed it. The seal of another KT
says nothing here, and nobody without the key can make one.
"""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.foreign.installed import is_installed
from kohakuterrarium.core.config.foreign.parts import (
    HERE,
    Part,
    folder_part,
    option_parts,
    parts_of,
    search_part,
)
from kohakuterrarium.session.own.seals import is_older, is_sealed, seal
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.utils.limits import current_limits
from kohakuterrarium.utils.moved import follow, has_moved

# In the metadata: by the fingerprint of each part the seals of those that ran it.
OWN_PARTS = "own_parts"


class Known:
    """Whether a part of one session may be used.

    ``whole`` is a session of one's own in which nothing is asked for. ``fingerprints``
    are the parts that are known, besides all that is installed. ``guard_defaults`` are
    what the user has new creatures start with, by plugin.
    """

    def __init__(
        self,
        fingerprints: Collection[str] = (),
        *,
        whole: bool = False,
        guard_defaults: Mapping[str, Any] | None = None,
    ) -> None:
        self.whole = whole
        self.fingerprints = frozenset(fingerprints)
        self.guard_defaults = guard_defaults or {}

    def __call__(self, part: Part, entry: Any, folder: str) -> bool:
        if self.whole or part.fingerprint in self.fingerprints:
            return True
        return is_installed(part, entry, folder)

    def has(self, part: Part) -> bool:
        """Whether the session itself had ``part`` here."""
        return self.whole or part.fingerprint in self.fingerprints


EVERYTHING = Known(whole=True)


def known_in(
    path: str | Path,
    meta: Mapping[str, Any],
    *,
    also: Collection[str] = (),
    limited: bool = False,
    guard_defaults: Mapping[str, Any] | None = None,
) -> Known:
    """What of the session at ``path`` is known here (blocking).

    ``meta`` is its metadata as it is in the file. ``also`` are the fingerprints of
    parts that another machine of this user knows.
    """
    if is_older(path):
        return EVERYTHING
    sealed = sealed_in(meta.get(OWN_PARTS), limited=limited)
    known = sealed | _moved(meta, sealed) | set(also)
    return Known(known, guard_defaults=guard_defaults)


def sealed_in(said: Any, *, limited: bool = False) -> set[str]:
    """The fingerprints that ``said``, the seals of a session, has a seal of here for."""
    rows = said.items() if isinstance(said, Mapping) else ()
    return {
        str(one) for one, seals in rows if is_sealed(str(one), seals, limited=limited)
    }


def _moved(meta: Mapping[str, Any], sealed: Collection[str]) -> set[str]:
    """The fingerprints of ``sealed`` parts that name another path since KT was moved."""
    if not sealed or not has_moved():
        return set()
    before = {part.place: part for part in saved_parts(meta)}
    after = {part.place: part for part in saved_parts(follow(dict(meta)))}
    return {
        after[place].fingerprint
        for place, part in before.items()
        if place in after and part.fingerprint in sealed
    }


def saved_parts(meta: Mapping[str, Any]) -> Iterable[Part]:
    """The parts of every creature that the metadata of a session has."""
    manifest = meta.get(MANIFEST_KEY)
    creatures = manifest.get("creatures") if isinstance(manifest, Mapping) else None
    if not creatures:
        creatures = [meta]
    for number, one in enumerate(creatures):
        if not isinstance(one, Mapping):
            continue
        config = one.get("config_snapshot")
        found = list(parts_of(config)) if isinstance(config, Mapping) else []
        if one.get("pwd"):
            found.append(folder_part(str(one["pwd"])))
        yield from (replace(part, place=(number, *part.place)) for part in found)


def vouch(store: Any, parts: Iterable[Part], *, limited: bool = False) -> None:
    """Write into a session that this KT ran or was allowed to use ``parts``."""
    add_seals(store, (part.fingerprint for part in parts), limited=limited)


def add_seals(
    store: Any, fingerprints: Iterable[str], *, limited: bool = False
) -> None:
    """Seal ``fingerprints`` in a session that is open."""
    meta = getattr(store, "meta", None)
    if meta is None or getattr(store, "read_only", False):
        return
    if seals := seals_with(meta.get(OWN_PARTS), fingerprints, limited=limited):
        meta[OWN_PARTS] = seals


def is_from_here(store: Any) -> bool:
    """Whether a session that is open began here, or was allowed all it names."""
    limited = current_limits() is not None
    return HERE.fingerprint in sealed_in(store.meta.get(OWN_PARTS), limited=limited)


def comes_from_elsewhere(store: Any) -> None:
    """Have a session count as one from elsewhere; what it is known to run stays."""
    said = store.meta.get(OWN_PARTS)
    if isinstance(said, Mapping) and HERE.fingerprint in said:
        kept = {one: seals for one, seals in said.items() if one != HERE.fingerprint}
        store.meta[OWN_PARTS] = kept


def seals_with(
    said: Any, fingerprints: Iterable[str], *, limited: bool = False
) -> dict[str, list[str]] | None:
    """``said``, the seals of a session, with those of this KT for ``fingerprints``.

    None when it has them all.
    """
    known = dict(said) if isinstance(said, Mapping) else {}
    new = {}
    for one in fingerprints:
        own, there = seal(one, limited=limited), list(known.get(one) or ())
        if own not in there:
            new[one] = [*there, own]
    return {**known, **new} if new else None


def share_seals(source: Any, target: Any) -> None:
    """Have a session that KT makes of another one say the same of its parts."""
    said = source.meta.get(OWN_PARTS)
    if not isinstance(said, Mapping) or not said:
        return
    there = target.meta.get(OWN_PARTS)
    joined = dict(there) if isinstance(there, Mapping) else {}
    for one, seals in said.items():
        joined[one] = list(dict.fromkeys([*(joined.get(one) or ()), *seals]))
    if joined != there:
        target.meta[OWN_PARTS] = joined


def vouch_options(store: Any, key: str, options: Any, *, limited: bool = False) -> None:
    """:func:`vouch` for the options that a session keeps under ``key``."""
    row = key.rpartition(":")[2]
    vouch(store, option_parts(row, options), limited=limited)


def vouch_search(store: Any, embedding: Any) -> None:
    """:func:`vouch` for the model that a session is searched with."""
    if isinstance(embedding, Mapping):
        limited = current_limits() is not None
        vouch(store, search_part(embedding), limited=limited)


def may_search_with(store: Any, embedding: Mapping[str, Any]) -> bool:
    """Whether a session may be searched with the model that it names (blocking)."""
    parts = list(search_part(embedding))
    if not parts:
        return True
    meta = {OWN_PARTS: store.meta.get(OWN_PARTS)}
    known = known_in(store.path, meta, limited=current_limits() is not None)
    return all(known(part, embedding, "") for part in parts)


__all__ = [
    "EVERYTHING",
    "Known",
    "OWN_PARTS",
    "add_seals",
    "comes_from_elsewhere",
    "is_from_here",
    "known_in",
    "may_search_with",
    "saved_parts",
    "sealed_in",
    "seals_with",
    "share_seals",
    "vouch",
    "vouch_options",
    "vouch_search",
]
