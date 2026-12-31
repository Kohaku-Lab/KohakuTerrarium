"""What a session that is resumed may use, and where its creatures work instead."""

import os
import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.foreign.left_out import LeftOut
from kohakuterrarium.core.config.foreign.parts import folder_part, recipe_part
from kohakuterrarium.core.config.foreign.sifting import Left, sift
from kohakuterrarium.core.config.secrets.fields import Place
from kohakuterrarium.core.config.secrets.home import filled_config
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.own.parts import (
    EVERYTHING,
    Known,
    known_in,
)
from kohakuterrarium.session.store.joined.names import MANIFEST_KEY
from kohakuterrarium.utils.config_dir import config_dir, saved_sessions_dirs
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.file.scope import share_of
from kohakuterrarium.utils.limits import current_limits

# The label in a manifest of a creature whose config is not in the session.
CONFIG = "config"


@dataclass(frozen=True)
class Asked:
    """What whoever resumes a session says of its parts.

    ``everything`` uses all that its file names. ``fingerprints`` are parts that another
    machine of the same user knows. ``guard_defaults`` are what the user has new
    creatures start with, by plugin.
    """

    everything: bool = False
    fingerprints: Collection[str] = ()
    guard_defaults: Mapping[str, Any] | None = None


def known_of(path: Path, meta: Mapping[str, Any], asked: Asked = Asked()) -> Known:
    """What of the session at ``path`` may be used here (blocking)."""
    if asked.everything:
        return EVERYTHING
    limited = current_limits() is not None
    return known_in(
        path,
        meta,
        also=asked.fingerprints,
        limited=limited,
        guard_defaults=asked.guard_defaults,
    )


# What the creatures of a recipe that is resumed may use; None outside of a resume.
_building: ContextVar[Known | None] = ContextVar("known_parts", default=None)


@contextmanager
def building_known(known: Known) -> Iterator[None]:
    """Build every creature inside with only what ``known`` allows."""
    token = _building.set(known)
    try:
        yield
    finally:
        _building.reset(token)


def readable(source: str | None) -> str:
    """The place of a config, "" for one on a computer that the session alone names.

    Inside of :func:`building_known`; to read such a file would sign in there.
    """
    known = _building.get()
    if not source or known is None or not share_of(source):
        return source or ""
    return source if known.has(recipe_part(source)) else ""


def unread_sources(meta: Mapping[str, Any]) -> list[str]:
    """The files on another computer that creatures of a session wait to be read from."""
    manifest = meta.get(MANIFEST_KEY)
    if not isinstance(manifest, Mapping):
        source = str(meta.get("config_path") or "")
        waits = not meta.get("config_snapshot") and share_of(source)
        return [source] if waits else []
    found = (
        str(one.get("source_ref") or "")
        for one in manifest.get("creatures") or ()
        if isinstance(one, Mapping) and CONFIG in (one.get("injected_runtime") or ())
    )
    return [source for source in dict.fromkeys(found) if share_of(source)]


def built_known() -> Known:
    """What creatures may use that are built now."""
    return _building.get() or EVERYTHING


def sifted_config(
    config: AgentConfig, known: Known | None = None
) -> tuple[AgentConfig, LeftOut | None]:
    """A config from a file of this computer with what a resumed session may use."""
    known = known or _building.get()
    if known is None or known.whole:
        return config, None
    kept, left = sift(pack_agent_config(config), known)
    found = LeftOut()
    found.take(known, left)
    return (unpack_agent_config(kept) if left else config), found


def sifted_snapshot(
    snapshot: dict[str, Any], known: Known, *sources: str | None
) -> tuple[dict[str, Any], dict[Place, str], list[Left]]:
    """A saved config with what may be used and its secrets, the marks of those that are
    nowhere, and what is left out (blocking).

    ``sources`` are further places of its config file.
    """
    if known.whole:
        return *filled_config(snapshot, *sources), []
    kept, left = sift(snapshot, known)
    near = share_of(str(kept.get("agent_path") or ""))
    reachable = [one for one in sources if one and share_of(one) in ("", near)]
    return *filled_config(kept, *reachable), left


def folder_here(path: Path, folder: str, known: Known, *, chosen: bool = False) -> str:
    """Where a creature works that its session at ``path`` has in ``folder`` (blocking).

    That is ``folder`` when it is known or ``chosen`` by the user, else one of KT.
    """
    if chosen or not folder or known.has(folder_part(folder)):
        return folder
    instead = stand_in_folder(path)
    instead.mkdir(parents=True, exist_ok=True)
    return str(instead.resolve())


def legacy_folder(path: Path, folder: str, known: Known) -> str | None:
    """:func:`folder_here` for a session without a manifest; None when it stays.

    That is also so for a folder that is not there: the user is asked for another.
    """
    if not folder or known.has(folder_part(folder)):
        return None
    if not share_of(folder) and not os.path.isdir(folder):
        return None
    return folder_here(path, folder, known)


def stand_in_folder(path: Path) -> Path:
    """The folder for a session whose own one was not allowed yet."""
    name = re.sub(r"[^\w.-]+", "-", normalize_session_stem(path)).strip(".-")
    for sessions in saved_sessions_dirs()[1:]:
        if real_path(path).is_relative_to(real_path(sessions)):
            return sessions.parent / "work" / (name or "session")
    return config_dir() / "work" / (name or "session")


def unread_folders(path: Path, meta: Mapping[str, Any]) -> frozenset[str]:
    """The creatures whose saved folder is on a computer that this one does not know.

    To look whether such a folder is there would sign in to that computer (blocking).
    """
    found = list(_shared_folders(meta))
    if not found:
        return frozenset()
    known = known_of(path, meta)
    return frozenset(cid for cid, part in found if not known.has(part))


def is_unread(path: Path, meta: Mapping[str, Any]) -> bool:
    """:func:`unread_folders` for a session without a manifest."""
    folder = str(meta.get("pwd") or "")
    if not share_of(folder):
        return False
    return not known_of(path, meta).has(folder_part(folder))


def _shared_folders(meta: Mapping[str, Any]) -> Iterator[tuple[str, Any]]:
    manifest = meta.get(MANIFEST_KEY)
    creatures: Iterable[Any] = (
        manifest.get("creatures") or () if isinstance(manifest, Mapping) else ()
    )
    for one in creatures:
        if isinstance(one, Mapping) and share_of(str(one.get("pwd") or "")):
            yield str(one.get("creature_id")), folder_part(str(one["pwd"]))


__all__ = [
    "Asked",
    "CONFIG",
    "building_known",
    "built_known",
    "folder_here",
    "is_unread",
    "known_of",
    "legacy_folder",
    "readable",
    "sifted_config",
    "sifted_snapshot",
    "stand_in_folder",
    "unread_folders",
    "unread_sources",
]
