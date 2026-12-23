"""Listens for the Symbionts of every account as long as the server runs."""

from pathlib import Path

from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.managers.keeper import AccountManagers, Keeper
from kohakuterrarium.studio.symbionts.record import present_symbionts, symbionts_folder


class SymbiontKeeper(Keeper):
    KIND = "symbionts"
    WHOSE = "Log in: an agent that manages KT works for an account"

    def _has_saved(self, session_dir: Path) -> bool:
        return bool(present_symbionts(symbionts_folder(session_dir)))


def symbionts_of(conn: HTTPConnection, user: User | None) -> AccountManagers:
    """The Symbionts of an account."""
    return conn.app.state.symbiont_keeper.of(user)


__all__ = ["SymbiontKeeper", "symbionts_of"]
