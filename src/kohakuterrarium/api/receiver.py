"""The person who gets a copy: another account of this server, by its user name."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.account_folder import account_folder
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.host_paths import HostPaths, user_paths
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.namespace import user_session_dir
from kohakuterrarium.api.auth.users import get_user_by_username
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.sessions.giving.reach import Reach


class GiveRequest(BaseModel):
    """``to``: the user name of the person who gets the copy."""

    to: str = Field(..., min_length=1, max_length=64)


@dataclass(frozen=True)
class Receiver:
    """An account with the folder its sessions are saved in."""

    app: Any
    user: User
    folder: Path

    def works_in(self, pwd: str) -> str:
        """``pwd`` when a session of theirs may work there, else their own work folder."""
        if pwd and os.path.isdir(pwd):
            if not user_paths(self.app, self.user).refuses(pwd, "write"):
                return pwd
        return str(account_folder(self.user.id) or pwd)

    async def look(self) -> None:
        """Have the lists of this person show what arrived in their folder."""
        await run_in_io_executor(self._look)

    def _look(self) -> None:
        index = get_session_index_default(self.folder)
        reconcile_guarded(self.folder, index, full_rescan=False)


def reach_of(paths: HostPaths) -> Reach:
    """What the caller may read of the files that go along with a copy."""
    return Reach(private_closed=not paths.everything, here=paths.places())


async def receiver_of(request: Request, name: str) -> Receiver:
    """The account called ``name``; 404 when there is none."""

    def find() -> Receiver | None:
        with connection() as conn:
            user = get_user_by_username(conn, name)
        if user is None:
            return None
        return Receiver(request.app, user, user_session_dir(user.id))

    found = await run_in_io_executor(find)
    if found is None:
        detail = {
            "error": "no_such_person",
            "username": name.strip(),
            "message": f"nobody on this server is called {name.strip()!r}",
        }
        raise HTTPException(404, detail)
    return found


__all__ = ["GiveRequest", "Receiver", "reach_of", "receiver_of"]
