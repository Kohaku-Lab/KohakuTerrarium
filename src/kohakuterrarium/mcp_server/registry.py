"""Which folders the MCP server may work in, as saved records."""

import json
import uuid
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from kohakuterrarium.hosting.records import workspace_identity, write_json
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.file.lock import FileLock
from kohakuterrarium.utils.moved import now_at


class WorkspaceRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    workspace_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    path: str
    registration_id: str = Field(default_factory=lambda: uuid.uuid4().hex)


def _now(saved: object) -> WorkspaceRegistration:
    """One saved registration, with its folder where it is after KT was moved."""
    found = WorkspaceRegistration.model_validate(saved)
    if (path := now_at(found.path)) == found.path:
        return found
    return found.model_copy(update={"path": workspace_identity(Path(path))})


class WorkspaceRegistry:
    """Atomic registration records; names are independent of directory identity."""

    def __init__(self, path: Path):
        self.path = path
        self.lock = FileLock(path.with_suffix(".lock"))

    def read(self) -> dict[str, WorkspaceRegistration]:
        try:
            raw = json.loads(read_all(self.path, encoding="utf-8"))
        except FileNotFoundError:
            return {}
        if (
            not isinstance(raw, dict)
            or raw.get("version") != 1
            or not isinstance(raw.get("workspaces"), list)
        ):
            raise ValueError("Invalid workspace registry")
        values = [_now(v) for v in raw["workspaces"]]
        result = {v.workspace_id: v for v in values}
        if len(result) != len(values):
            raise ValueError("Duplicate workspace registration")
        return result

    def _save(self, entries):
        write_json(
            self.path,
            {"version": 1, "workspaces": [v.model_dump() for v in entries.values()]},
        )

    def add(self, name: str, path: Path) -> WorkspaceRegistration:
        if not path.expanduser().is_dir():
            raise ValueError("workspace must be an existing directory")
        entry = WorkspaceRegistration(workspace_id=name, path=workspace_identity(path))
        with self.lock:
            entries = self.read()
            if name in entries:
                raise ValueError("Workspace name already registered")
            entries[name] = entry
            self._save(entries)
        return entry

    def remove(self, name: str, registration_id: str):
        with self.lock:
            entries = self.read()
            if name not in entries or entries[name].registration_id != registration_id:
                raise ValueError("Workspace registration changed")
            del entries[name]
            self._save(entries)
