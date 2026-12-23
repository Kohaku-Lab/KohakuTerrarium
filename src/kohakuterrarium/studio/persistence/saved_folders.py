"""The folders the creatures of a saved session worked in."""

from pathlib import Path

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


__all__ = ["LEGACY", "saved_folders"]
