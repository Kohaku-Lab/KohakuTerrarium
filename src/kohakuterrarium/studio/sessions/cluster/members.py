"""How a saved session file names the members of its team."""

from pathlib import Path

from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem


def saved_member(session_id: str, node: str, path: Path) -> dict[str, str]:
    """The entry of a member, with the name of its file where that is not its id."""
    entry = {"sid": session_id, "on_node": node}
    if (name := normalize_session_stem(path)) != session_id:
        entry["file"] = name
    return entry


__all__ = ["saved_member"]
