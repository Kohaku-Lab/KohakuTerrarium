"""Check and list the folders named for a limited account."""

from kohakuterrarium.api.auth.accounts.kinds import (
    HOST,
    folders_on,
    machines,
    split_folder,
)
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.host_paths import HostPaths
from kohakuterrarium.utils.file.path import coerce_fs_path


def open_folders(paths: HostPaths, user: User) -> list[dict[str, str]]:
    """Every folder open to a limited account with its machine, its own first."""
    here = [{"node": HOST, "path": str(path)} for path in paths.folders()]
    return here + [
        {"node": machine, "path": path}
        for machine in machines(user.folders)
        for path in folders_on(user.folders, machine)
    ]


class FolderRefused(ValueError):
    """A named folder that an account cannot be given, with a ``code`` for the page."""

    def __init__(self, code: str, folder: str, message: str) -> None:
        super().__init__(f"{message}: {folder}")
        self.code = code
        self.folder = folder


def checked_folders(entries: list[str]) -> list[str]:
    """``entries`` without blanks and repeats; ``FolderRefused`` for a wrong one.

    Only folders of this server can be looked at. The machine that has another one
    judges it when it is used.
    """
    kept = list(dict.fromkeys(entry.strip() for entry in entries if entry.strip()))
    for entry in kept:
        machine, path = split_folder(entry)
        if machine != HOST:
            continue
        try:
            folder = coerce_fs_path(path)
        except (OSError, RuntimeError, ValueError) as exc:
            raise FolderRefused("folder_missing", entry, "Not a folder") from exc
        if not folder.is_absolute() or not folder.is_dir():
            raise FolderRefused("folder_missing", entry, "Not a folder on this server")
        if folder.resolve() not in HostPaths(limited=True, named=[path]).folders():
            raise FolderRefused(
                "folder_closed", entry, "This folder holds KohakuTerrarium's data"
            )
    return kept


__all__ = ["FolderRefused", "checked_folders", "open_folders"]
