"""Listens for the Symbionts of every account as long as the server runs."""

from pathlib import Path
from typing import Any

from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.managers.keeper import Keeper
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.symbionts.host import SymbiontHost
from kohakuterrarium.studio.symbionts.record import saved_symbionts, symbionts_folder


class SymbiontKeeper(Keeper[SymbiontHost]):
    WHOSE = "Log in: an agent that manages KT works for an account"

    def _make(self, service: Any, reach: Reach) -> SymbiontHost:
        return SymbiontHost(service, reach)

    def _has_saved(self, session_dir: Path) -> bool:
        return bool(saved_symbionts(symbionts_folder(session_dir)))


async def symbionts_of(conn: HTTPConnection, user: User | None) -> SymbiontHost:
    """The Symbionts of an account."""
    return await conn.app.state.symbiont_keeper.host(user)


__all__ = ["SymbiontKeeper", "symbionts_of"]
