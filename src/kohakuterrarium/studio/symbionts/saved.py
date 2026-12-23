"""Which Symbionts are kept, and where; it loads nothing of what a living one needs."""

from pathlib import Path

SYMBIONT_FILE = "symbiont.json"


def symbionts_folder(session_dir: Path) -> Path:
    """Where those of the account are kept whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "symbionts"


def saved_symbionts(root: Path) -> list[Path]:
    """The folder of every Symbiont below ``root``."""
    if not root.is_dir():
        return []
    return sorted(path.parent for path in root.glob(f"*/{SYMBIONT_FILE}"))


__all__ = ["SYMBIONT_FILE", "saved_symbionts", "symbionts_folder"]
