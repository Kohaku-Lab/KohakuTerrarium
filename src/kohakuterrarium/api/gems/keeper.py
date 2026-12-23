"""Lets the Gems of every account live as long as the server runs."""

from pathlib import Path
from typing import Any

from kohakuterrarium.api.managers.keeper import Keeper
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.gems.record.folder import gems_folder, saved_gems
from kohakuterrarium.studio.manage.caller import Reach


class GemKeeper(Keeper[GemHost]):
    WHOSE = "Log in: a Gem belongs to an account"

    def _make(self, service: Any, reach: Reach) -> GemHost:
        return GemHost(service, reach)

    def _has_saved(self, session_dir: Path) -> bool:
        return bool(saved_gems(gems_folder(session_dir)))


__all__ = ["GemKeeper"]
