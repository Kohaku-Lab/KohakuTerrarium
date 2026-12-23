"""The line ``install.sh`` adds to a shell's start file to put ``kt`` on PATH."""

import os
from pathlib import Path

# MARK in packaging/terminal/install.sh
PATH_MARK = "# added by the KohakuTerrarium installer"


def _start_files(home: Path) -> list[Path]:
    zsh = Path(os.environ.get("ZDOTDIR") or home)
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    return [
        home / ".bashrc",
        home / ".bash_profile",
        home / ".bash_login",
        home / ".profile",
        *dict.fromkeys((zsh / ".zshrc", home / ".zshrc")),
        config / "fish" / "conf.d" / "kohakuterrarium.fish",
    ]


def remove_from_path(home: Path) -> list[Path]:
    """Take the marked line out of every start file; returns the changed files."""
    changed = []
    for path in _start_files(home):
        try:
            lines = path.read_bytes().splitlines(keepends=True)
            kept = [line for line in lines if PATH_MARK.encode() not in line]
            if len(kept) != len(lines):
                path.write_bytes(b"".join(kept))
                changed.append(path)
        except OSError:
            continue
    return changed


__all__ = ["PATH_MARK", "remove_from_path"]
