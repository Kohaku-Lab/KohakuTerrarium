"""The folders agents start in, the same list ``kt mcp-serve`` keeps."""

import os
import re
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.hosting.records import workspace_identity
from kohakuterrarium.mcp_server.registry import WorkspaceRegistry
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.file.lock import FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_LONGEST_NAME = 60
_LOCK_SECONDS = 5


def folder_registry() -> WorkspaceRegistry:
    path = config_path() / "mcp-serve" / "endpoint" / "workspaces.json"
    return WorkspaceRegistry(path)


def _name_for(path: Path, taken: set[str]) -> str:
    plain = re.sub(r"[^A-Za-z0-9_.-]+", "-", path.name).strip("-._")
    plain = plain[:_LONGEST_NAME] or "folder"
    name, number = plain, 2
    while name in taken:
        name, number = f"{plain}-{number}", number + 1
    return name


class Folders:
    """Names and places of the chosen folders. Methods block for a moment."""

    def __init__(self, registry: WorkspaceRegistry | None = None) -> None:
        self.registry = registry or folder_registry()

    def rows(self) -> list[dict[str, Any]]:
        try:
            entries = self.registry.read().values()
        except (OSError, ValueError) as exc:
            logger.warning("The list of folders is damaged", error=str(exc))
            return []
        # The list keeps folders in small letters on Windows; people see the real name.
        return [
            {
                "id": entry.workspace_id,
                "path": str(Path(entry.path).resolve()),
                "there": os.path.isdir(entry.path),
            }
            for entry in entries
        ]

    def add(self, path: str) -> str:
        """Let agents start in a folder; returns its name."""
        folder = Path(path).expanduser()
        if not path.strip() or not folder.is_absolute() or not folder.is_dir():
            raise InvalidRequestError("This folder does not exist.")
        identity = workspace_identity(folder)
        deadline = time.monotonic() + _LOCK_SECONDS
        while True:
            entries = self.registry.read()
            for entry in entries.values():
                if entry.path == identity:
                    return entry.workspace_id
            name = _name_for(folder.resolve(), set(entries))
            # Another server or command may add one at the same moment.
            with suppress(FileLockBusy):
                self.registry.add(name, folder)
                return name
            if time.monotonic() > deadline:
                raise ConflictError("The list of folders is in use.")
            time.sleep(0.05)

    def remove(self, name: str) -> None:
        """Take a folder off the list; its files stay."""
        entry = self.registry.read().get(name)
        if entry is None:
            raise NotFoundError("This folder is not in the list.")
        self.registry.remove(name, entry.registration_id)


__all__ = ["Folders", "folder_registry"]
