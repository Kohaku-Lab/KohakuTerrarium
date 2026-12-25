"""Listens for the Symbionts of every account as long as the server runs."""

from pathlib import Path

from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.managers.keeper import AccountManagers, Keeper
from kohakuterrarium.studio.symbionts.saved import saved_symbionts, symbionts_folder
from kohakuterrarium.utils.deferred import deferred

present_symbionts = deferred(
    "kohakuterrarium.studio.symbionts.record:present_symbionts"
)


class SymbiontKeeper(Keeper):
    KIND = "symbionts"
    WHOSE = "Log in: an agent that manages KT works for an account"

    def _has_saved(self, session_dir: Path) -> bool:
        folder = symbionts_folder(session_dir)
        return bool(saved_symbionts(folder) and present_symbionts(folder))


def symbionts_of(conn: HTTPConnection, user: User | None) -> AccountManagers:
    """The Symbionts of an account."""
    return conn.app.state.symbiont_keeper.of(user)


__all__ = ["SymbiontKeeper", "symbionts_of"]
