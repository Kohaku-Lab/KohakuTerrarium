"""The folders the creatures of a saved session worked in."""

from dataclasses import dataclass
from pathlib import Path

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.workspace_move import read_resume_workspace_meta
from kohakuterrarium.studio.persistence.giving.files import place_below
from kohakuterrarium.terrarium.graph.manifest import (
    ELSEWHERE_KEY,
    LEFT_KEY,
    MANIFEST_KEY,
    names_of,
    parse_manifest,
)
from kohakuterrarium.terrarium.resume.workspace_move import preview_workspace_move

# Stands for the one folder of a session saved without a manifest.
LEGACY = "legacy"


def saved_folders(path: Path) -> dict[str, str]:
    """The saved folder of each creature, or of the whole session under ``LEGACY``."""
    meta = read_resume_workspace_meta(
        path, preview=preview_workspace_move, reader=read_session_meta
    )
    raw = meta.get(MANIFEST_KEY)
    if raw is None:
        return {LEGACY: str(meta.get("pwd") or "")}
    return {
        item.creature_id: str(item.pwd or "") for item in parse_manifest(raw).creatures
    }


def saved_folder_of(path: Path, creature: str) -> str:
    """The folder the saved creature worked in, by its name or id; empty if unknown."""
    meta = read_session_meta(path, keys=(MANIFEST_KEY, "pwd", "agents"))
    if raw := meta.get(MANIFEST_KEY):
        for one in parse_manifest(raw).creatures:
            if creature in (one.name, one.creature_id):
                return str(one.pwd or "")
        return ""
    return str(meta.get("pwd") or "") if creature in (meta.get("agents") or ()) else ""


@dataclass(frozen=True)
class _Seen:
    """Where the files are that a creature of a saved session names: at ``place``, or in
    ``folder`` of this computer; some may be of another one when it is not ``sure``."""

    place: str = ""
    folder: str = ""
    sure: bool = True


def _seen(path: Path, creature: str) -> _Seen:
    meta = read_session_meta(path, keys=(MANIFEST_KEY, ELSEWHERE_KEY, LEFT_KEY))
    known = meta.get(ELSEWHERE_KEY) or {}
    away = {*known, *(name for names in known.values() for name in names)}
    raw = meta.get(MANIFEST_KEY)
    for one in parse_manifest(raw).creatures if raw else ():
        called = names_of(one)
        if not creature or creature in called:
            text = str((one.config_snapshot or {}).get("works_at") or "")
            return _Seen(text, str(one.pwd or ""), not called & away)
    # It left the session, or nobody knows it: then it worked here only if nobody was
    # away, or if it is known to have left without.
    left = [{*one} for one in (meta.get(LEFT_KEY) or {}).items() if creature in one]
    return _Seen(sure=not away or bool(left) and not any(one & away for one in left))


def saved_place_of(path: Path, creature: str) -> str:
    """The text of the other place at which the tools of the saved creature worked last;
    empty for this computer. Without a name the first creature is meant."""
    return _seen(path, creature).place


def worked_elsewhere(path: Path, creature: str) -> bool:
    """Whether a file that the saved creature names may be one of another computer,
    although it works on this one now or has left."""
    return not _seen(path, creature).sure


def require_here(path: Path, creature: str = "", name: str = "") -> None:
    """Raise unless the file ``name`` that a creature of the session names is one of the
    computer it lives on: one of another place is read over its line while it runs, and
    never here.

    Of a creature that worked elsewhere before, only what lies in its folder is of here.
    """
    seen = _seen(path, creature)
    if seen.place:
        raise WorkspaceFileError(
            "away",
            f"This file is on {parse_place(seen.place).label}, where the creature works. "
            "Go on with the conversation to see it",
        )
    of_here = name and seen.folder and place_below(seen.folder, name)
    if not seen.sure and not of_here:
        raise WorkspaceFileError(
            "away",
            "This file may be on another computer, where a creature of this conversation "
            "worked",
        )


__all__ = [
    "LEGACY",
    "require_here",
    "saved_folder_of",
    "saved_folders",
    "saved_place_of",
    "worked_elsewhere",
]
