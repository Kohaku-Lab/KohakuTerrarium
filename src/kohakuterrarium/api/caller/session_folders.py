"""Where a request may open saved sessions by name.

Every route with a saved-session name in its URL asks :class:`SessionFolders`, so
a name means the caller's own session first and never another user's. Without
accounts there is one folder and one lookup.
"""

import os
from pathlib import Path
from typing import Any

from fastapi import Depends
from kohakuvault.errors import KohakuVaultError
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import resolve_request_session_dir
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store.owners import OWNERS_KEY, owners_of
from kohakuterrarium.studio.persistence import store as persistence_store
from kohakuterrarium.studio.persistence.session_index import (
    SessionIndex,
    get_session_index_default,
    open_session_index,
)
from kohakuterrarium.studio.persistence.session_index.joined import (
    JoinedIndex,
    as_one_index,
)
from kohakuterrarium.studio.persistence.viewer.paths import (
    listing_folder,
    resolve_session_path,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class SessionFolders:
    """The session folders one caller may open, their own first.

    Of the last folder a ``shared_owner`` sees the sessions they started, and opens those
    and, by their full name, the ones that name no owner. ``None`` stands for all of them.
    """

    def __init__(
        self, own: Path, *others: Path, shared_owner: str | None = None
    ) -> None:
        unique: dict[str, Path] = {}
        for folder in (own, *others):
            unique.setdefault(os.path.normcase(os.path.abspath(folder)), folder)
        self._folders = tuple(unique.values())
        self._shared_owner = shared_owner

    def listed(self) -> list[tuple[Path, str | None]]:
        """Folders the list reads, in lookup order, and whose sessions of each."""
        listed: list[tuple[Path, str | None]] = [(path, None) for path in self._folders]
        listed[-1] = (self._folders[-1], self._shared_owner)
        return listed

    def whole(self) -> list[Path]:
        """The folders of which the caller's list shows every session."""
        return [folder for folder, owner in self.listed() if owner is None]

    def holds(self, path: str | Path) -> bool:
        """Whether one of the folders lists the session file at ``path``."""
        home = os.path.normcase(os.path.abspath(listing_folder(path)))
        return any(
            home == os.path.normcase(os.path.abspath(one)) for one in self._folders
        )

    @property
    def own(self) -> Path:
        """The folder the caller's sessions are saved in."""
        return self._folders[0]

    @property
    def widest(self) -> Path:
        """The shared folder for those who may see all of it, otherwise the caller's own."""
        return self.own if self._shared_owner is not None else self._folders[-1]

    def index(self, *, ready: bool = True) -> SessionIndex | JoinedIndex:
        """Every session of the caller's list, as one index (requires blocking).

        Without ``ready`` it does not wait for the first look at the files.
        """
        read = get_session_index_default if ready else open_session_index
        return as_one_index(*((read(path), owner) for path, owner in self.listed()))

    def placed(self) -> list[tuple[SessionIndex, dict[str, Any]]]:
        """Every file of the caller's list with the index it is from (requires blocking)."""
        parts = ((open_session_index(path), owner) for path, owner in self.listed())
        return JoinedIndex(*parts).placed(every_file=True)

    def attempts(self) -> list[tuple[Path, bool]]:
        """``(folder, partial)`` lookups in order: exact names go before partial ones."""
        if len(self._folders) == 1:
            return [(self.own, True)]
        return [
            (folder, partial) for partial in (False, True) for folder in self._folders
        ]

    def _found(self, name: str, folder: Path, partial: bool) -> Path | None:
        """The file of session ``name`` in ``folder``, when the caller may open it."""
        path = resolve_session_path(name, folder, partial=partial)
        if path is None or self._opens_all(folder):
            return path
        try:
            meta = read_session_meta(path, keys=(OWNERS_KEY,))
        except (KohakuVaultError, OSError, RuntimeError, ValueError) as exc:
            logger.warning("No owner could be read", path=str(path), error=str(exc))
            return None
        owners = owners_of(meta)
        is_open = self._shared_owner in owners if owners else not partial
        return path if is_open else None

    def _opens_all(self, folder: Path) -> bool:
        return self._shared_owner is None or folder == self.own

    def reaches(self, name: str, folder: Path, partial: bool) -> bool:
        """Whether what lies in ``folder`` for session ``name`` is open to the caller."""
        if self._opens_all(folder) or self._found(name, folder, partial) is not None:
            return True
        # The files of a deleted session stay, and nothing names its owner any more.
        return not partial and resolve_session_path(name, folder, partial=False) is None

    def locate(self, name: str, *, exact: bool = False) -> tuple[Path | None, Path]:
        """The file of session ``name`` and its folder; ``None`` when it is unknown.

        A part of a name will do too, unless the ``exact`` one is wanted.
        """
        for folder, partial in self.attempts():
            path = self._found(name, folder, partial and not exact)
            if path is not None:
                return path, folder
        return None, self.own

    def find(self, name: str) -> Path | None:
        """The file of session ``name``."""
        return self.locate(name)[0]

    def exact(self, session_id: str) -> Path | None:
        """The file of the session with exactly this id."""
        return self.locate(session_id, exact=True)[0]

    def folder_of(self, name: str) -> Path:
        """The folder session ``name`` is in; the caller's own when it is unknown."""
        return self.own if len(self._folders) == 1 else self.locate(name)[1]


def get_session_owner(user: User | None = Depends(get_optional_user)) -> str:
    """Dependency: the owner of sessions this request starts; empty without account."""
    return str(user.id) if user is not None else ""


def get_session_folders(
    conn_info: HTTPConnection,
    session_dir: Path = Depends(resolve_request_session_dir),
    paths: HostPaths = Depends(get_host_paths),
    owner: str = Depends(get_session_owner),
) -> SessionFolders:
    """Dependency: own folder; operators and users of a lab host also the shared one."""
    if not get_auth_config(conn_info).multi_user_enabled:
        return SessionFolders(session_dir)
    lab_host = getattr(conn_info.app.state, "lab_mode", "") == "lab-host"
    if paths.everything or lab_host:
        return SessionFolders(
            session_dir,
            Path(persistence_store._session_dir()),
            shared_owner=None if paths.everything else owner,
        )
    return SessionFolders(session_dir)


__all__ = ["SessionFolders", "get_session_folders", "get_session_owner"]
