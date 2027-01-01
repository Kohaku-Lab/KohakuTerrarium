"""What of a session file this KT may use: what it ran itself, was allowed, or has.

A file says of each part that its KT ran how that KT sealed it, and for whom. The seal
of another KT, or for another account of this one, says nothing here, and nobody without
the key can make one.
"""

from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.foreign.installed import is_installed
from kohakuterrarium.core.config.foreign.parts import (
    HERE,
    WITH_LATE,
    Part,
    folder_part,
    option_parts,
    parts_of,
    search_part,
)
from kohakuterrarium.core.config.judged import Judged
from kohakuterrarium.session.own.seals import (
    is_older,
    is_sealed,
    sealer,
    was_made_here,
    whose,
)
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
        if part.late and self.has(HERE) and not self.has(WITH_LATE):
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
    if is_older(path) or (OWN_PARTS not in meta and was_made_here(path)):
        return EVERYTHING
    sealed = sealed_in(meta.get(OWN_PARTS), whose(path), limited=limited)
    known = sealed | _moved(meta, sealed) | set(also)
    return Known(known, guard_defaults=guard_defaults)


def sealed_in(said: Any, owner: str = "", *, limited: bool = False) -> set[str]:
    """The fingerprints in ``said``, the seals of a session, that are sealed here for
    ``owner``."""
    rows = said.items() if isinstance(said, Mapping) else ()
    by = sealer() if rows else None
    return {
        str(one)
        for one, seals in rows
        if is_sealed(str(one), seals, owner=owner, limited=limited, by=by)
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
    """The parts of every creature that the metadata of a session has.

    With them goes the mark that the late ones are among them.
    """
    yield WITH_LATE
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


def _fingerprints(config: Any) -> tuple[str, ...]:
    return tuple(part.fingerprint for part in parts_of(config))


_known_fingerprints = Judged(_fingerprints)


def saved_fingerprints(config: Mapping[str, Any], pwd: str) -> Iterator[str]:
    """The fingerprints of :func:`saved_parts` of one creature."""
    yield WITH_LATE.fingerprint
    yield from _known_fingerprints(config)
    if pwd:
        yield folder_part(pwd).fingerprint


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
    said, owner = meta.get(OWN_PARTS), owner_of(store)
    if seals := seals_with(said, fingerprints, owner=owner, limited=limited):
        meta[OWN_PARTS] = seals


def owner_of(store: Any) -> str:
    """:func:`whose` for a session that is open, which knows it (blocking otherwise)."""
    known = getattr(store, "account", None)
    return known if isinstance(known, str) else whose(store.path)


def is_from_here(store: Any) -> bool:
    """Whether a session that is open began here, or was allowed all it names."""
    limited = current_limits() is not None
    said = store.meta.get(OWN_PARTS)
    return HERE.fingerprint in sealed_in(said, owner_of(store), limited=limited)


def comes_from_elsewhere(store: Any) -> None:
    """Have a session count as one from elsewhere; what it is known to run stays."""
    said = store.meta.get(OWN_PARTS)
    if isinstance(said, Mapping) and HERE.fingerprint in said:
        kept = {one: seals for one, seals in said.items() if one != HERE.fingerprint}
        store.meta[OWN_PARTS] = kept


def seals_with(
    said: Any, fingerprints: Iterable[str], *, owner: str = "", limited: bool = False
) -> dict[str, list[str]] | None:
    """``said``, the seals of a session, with those for ``fingerprints`` and ``owner``.

    None when it has them all.
    """
    known = dict(said) if isinstance(said, Mapping) else {}
    new, by = {}, None
    for one in fingerprints:
        by = by or sealer()
        own = by(one, owner=owner, limited=limited)
        there = list(known.get(one) or ())
        if own not in there:
            new[one] = [*there, own]
    return {**known, **new} if new else None


def share_seals(
    source: Any, target: Any, renamed: Mapping[str, str] | None = None
) -> None:
    """Have a session that KT makes of another one say the same of its parts.

    ``renamed`` has the fingerprints that are others there, and which.
    """
    said, renamed = source.meta.get(OWN_PARTS), renamed or {}
    if not isinstance(said, Mapping) or not said:
        return
    there = target.meta.get(OWN_PARTS)
    joined = dict(there) if isinstance(there, Mapping) else {}
    for one, seals in said.items():
        if one in renamed:
            continue
        joined[one] = list(dict.fromkeys([*(joined.get(one) or ()), *seals]))
    if joined != there:
        target.meta[OWN_PARTS] = joined
    if renamed or owner_of(target) != owner_of(source):
        _seal_again(said, target, owner_of(source), renamed)


def keep_seals(target: Any, source: str | Path) -> None:
    """Have a session that KT made of the one at ``source``, for the same user, know
    what that one knew, also when it lies in another folder."""
    if owner_of(target) != whose(source):
        _seal_again(target.meta.get(OWN_PARTS), target, whose(source), {})


def _seal_again(said: Any, target: Any, owner: str, renamed: Mapping[str, str]) -> None:
    """Seal in ``target`` what ``said`` has sealed for ``owner``."""
    free = sealed_in(said, owner)
    for limited, known in (
        (False, free),
        (True, sealed_in(said, owner, limited=True) - free),
    ):
        add_seals(target, [renamed.get(one, one) for one in known], limited=limited)


def vouch_options(store: Any, key: str, options: Any, *, limited: bool = False) -> None:
    """:func:`vouch` for the options that a session keeps under ``key``."""
    row = key.rpartition(":")[2]
    vouch(store, option_parts(row, options), limited=limited)


def vouch_search(store: Any, embedding: Any) -> None:
    """:func:`vouch` for the model that a session is searched with."""
    if isinstance(embedding, Mapping):
        limited = current_limits() is not None
        vouch(store, search_part(embedding), limited=limited)


def search_seals(path: str | Path, embedding: Mapping[str, Any]) -> dict[str, Any]:
    """Seals for the index beside the session at ``path``, whose vectors a model made."""
    found = [part.fingerprint for part in search_part(embedding)]
    limited = current_limits() is not None
    return seals_with(None, found, owner=whose(path), limited=limited) or {}


def may_search_with(
    store: Any, embedding: Mapping[str, Any], beside: Any = None
) -> bool:
    """Whether a session may be searched with the model that it names (blocking).

    ``beside`` are the seals of its index, when that is what names it.
    """
    parts = list(search_part(embedding))
    if not parts:
        return True
    limited, path = current_limits() is not None, store.path
    also = sealed_in(beside, whose(path), limited=limited)
    known = known_in(
        path, {OWN_PARTS: store.meta.get(OWN_PARTS)}, also=also, limited=limited
    )
    # The index of a session of one's own was made here.
    if beside is not None and known.has(HERE):
        return True
    return all(known(part, embedding, "") for part in parts)


__all__ = [
    "EVERYTHING",
    "Known",
    "OWN_PARTS",
    "add_seals",
    "comes_from_elsewhere",
    "is_from_here",
    "keep_seals",
    "known_in",
    "owner_of",
    "may_search_with",
    "saved_fingerprints",
    "saved_parts",
    "sealed_in",
    "search_seals",
    "seals_with",
    "share_seals",
    "vouch",
    "vouch_options",
    "vouch_search",
]
