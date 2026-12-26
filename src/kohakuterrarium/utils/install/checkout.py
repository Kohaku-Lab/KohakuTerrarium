"""Whether a checkout of KT was changed since it was installed: asked at every start, so
it loads nothing and only looks at the times of two files."""

import sys
from pathlib import Path

_ASKS = Path(__file__).parents[4] / "pyproject.toml"
_NOTE = "kohakuterrarium-*.dist-info/direct_url.json"


def asks_anew() -> bool:
    """Whether what KT asks for was written after an installer read it."""
    try:
        asked = _ASKS.stat().st_mtime
        folders = [Path(one) for one in sys.path if one.endswith("-packages")]
        notes = [note for folder in folders for note in folder.glob(_NOTE)]
        return any(note.stat().st_mtime < asked for note in notes)
    except OSError:
        return False


__all__ = ["asks_anew"]
