"""Which Gems are kept, and where; it loads nothing of what a living one needs."""

from pathlib import Path

from kohakuterrarium.session.files import same_session
from kohakuterrarium.utils.file.atomic import read_json

GEM_FILE = "gem.json"


def gems_folder(session_dir: Path) -> Path:
    """Where the Gems of the account are kept whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "gems"


def saved_gems(root: Path) -> list[Path]:
    """The folder of every Gem below ``root``, oldest name first."""
    if not root.is_dir():
        return []
    return sorted(path.parent for path in root.glob(f"*/{GEM_FILE}"))


def gem_of(session: Path) -> str:
    """The name of the Gems whose own session is the file ``session``, else ""."""
    for folder in saved_gems(gems_folder(session.parent)):
        gem = read_json(folder / GEM_FILE)
        state = gem.get("state") if isinstance(gem, dict) else None
        own = state.get("session_path") if isinstance(state, dict) else ""
        if own and same_session(own, session):
            return str(gem.get("name") or folder.name)
    return ""


__all__ = ["GEM_FILE", "gem_of", "gems_folder", "saved_gems"]
