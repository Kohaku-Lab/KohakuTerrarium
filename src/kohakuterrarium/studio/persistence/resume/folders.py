"""The folders the creatures of a saved session worked in."""

from pathlib import Path

from kohakuterrarium.errors import WorkspaceFileError
from kohakuterrarium.hypha.place import parse_place
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.workspace_move import read_resume_workspace_meta
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY, parse_manifest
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


def saved_place_of(path: Path, creature: str) -> str:
    """The text of the other place at which the tools of the saved creature worked; empty
    for this computer. Without a name the first creature is meant."""
    raw = read_session_meta(path, keys=(MANIFEST_KEY,)).get(MANIFEST_KEY)
    for one in parse_manifest(raw).creatures if raw else ():
        if not creature or creature in (one.name, one.creature_id):
            return str((one.config_snapshot or {}).get("works_at") or "")
    return ""


def require_here(path: Path, creature: str = "") -> None:
    """Raise when the files that a creature of the saved session names lie at another
    place: they are read over its line while it runs, and never here."""
    if text := saved_place_of(path, creature):
        raise WorkspaceFileError(
            "away",
            f"This file is on {parse_place(text).label}, where the creature works. "
            "Go on with the conversation to see it",
        )


__all__ = [
    "LEGACY",
    "require_here",
    "saved_folder_of",
    "saved_folders",
    "saved_place_of",
]
