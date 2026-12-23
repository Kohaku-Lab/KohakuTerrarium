"""Which Gems are kept, and where; it loads nothing of what a living one needs."""

from pathlib import Path

GEM_FILE = "gem.json"


def gems_folder(session_dir: Path) -> Path:
    """Where the Gems of the account are kept whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "gems"


def saved_gems(root: Path) -> list[Path]:
    """The folder of every Gem below ``root``, oldest name first."""
    if not root.is_dir():
        return []
    return sorted(path.parent for path in root.glob(f"*/{GEM_FILE}"))


__all__ = ["GEM_FILE", "gems_folder", "saved_gems"]
