"""Where Claude Code and Codex keep what a user set up for every project."""

import os
from pathlib import Path


def claude_home(home: Path | None = None) -> Path:
    """The folder of Claude Code, below ``home`` unless the user moved it."""
    named = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(named).expanduser() if named else (home or Path.home()) / ".claude"


def codex_home(home: Path | None = None) -> Path:
    """The folder of Codex, below ``home`` unless the user moved it."""
    named = os.environ.get("CODEX_HOME")
    return Path(named).expanduser() if named else (home or Path.home()) / ".codex"


__all__ = ["claude_home", "codex_home"]
