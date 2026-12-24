"""Lets the Gems of every account live as long as the server runs."""

from pathlib import Path

from kohakuterrarium.api.managers.keeper import Keeper
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems


class GemKeeper(Keeper):
    KIND = "gems"
    WHOSE = "Log in: a Gems belongs to an account"

    def _has_saved(self, session_dir: Path) -> bool:
        return bool(saved_gems(gems_folder(session_dir)))


__all__ = ["GemKeeper"]
