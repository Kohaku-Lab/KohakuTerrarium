"""The MCP servers that every session of a project has, kept in the record of the project.

A project with servers is a saved one. Whether a folder belongs to it says
:class:`ProjectView`, as for its sessions: the deepest saved project around a folder
counts, and a found project is never inside a saved one.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.mcp_shapes import server_entries
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.persistence.projects.membership import (
    ProjectRoot,
    ProjectView,
)
from kohakuterrarium.studio.persistence.projects.ops import new_record
from kohakuterrarium.studio.persistence.projects.paths import (
    normalize_node,
)
from kohakuterrarium.studio.persistence.projects.store import (
    SERVERS,
    load_document,
    records_in,
    update_document,
)
from kohakuterrarium.utils.moved import follow

_HERE = "at:_host/"


def _entries(record: dict[str, Any]) -> list[dict[str, Any]]:
    return follow(server_entries(record.get(SERVERS) or []) or [])


def _with_servers(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """What decides for a folder: every saved project, the servers of those that have
    some."""
    return [
        {key: one[key] for key in ("id", "path", "node", SERVERS) if key in one}
        for one in records
        if not one.get("discovered")
    ]


def projects_on(file: Path, node: str) -> list[dict[str, Any]]:
    """The saved projects on the worker ``node``, as that machine finds them on itself."""
    there, found = f"at:{node}/", []
    records = _with_servers(records_in(file))
    if not any(one.get(SERVERS) for one in records):
        return []
    for one in records:
        lives = normalize_node(one.get("node"))
        if lives == node:
            found.append({**one, "node": None})
        elif lives.startswith(there):
            found.append({**one, "node": _HERE + lives.removeprefix(there)})
    return found


def servers_for(
    records: Iterable[dict[str, Any]], node: str, folder: str
) -> list[dict[str, Any]]:
    """The servers of the project that ``folder`` on ``node`` belongs to."""
    root = ProjectView(_with_servers(records), {}).resolve(node, folder)
    return _entries(root.record or {}) if root is not None else []


def project_servers(pid: str, *, user_id: int | None = None) -> list[dict[str, Any]]:
    """The servers of one project; none for one that is not saved."""
    document = load_document(user_id, to_show=True)
    record = next((one for one in document["projects"] if one["id"] == pid), {})
    return _entries(record)


def put_project_servers(
    project: ProjectRoot,
    servers: Iterable[dict[str, Any]],
    *,
    user_id: int | None = None,
) -> None:
    """Give every session of ``project`` servers; each replaces one of its name."""
    given = {one["name"]: dict(one) for one in servers}

    def mutate(document: dict[str, Any]) -> None:
        records = document["projects"]
        record = next((one for one in records if one["id"] == project.id), None)
        if record is None:
            record = new_record(project.id, project.path, project.node)
            records.append(record)
        record.pop("discovered", None)
        kept = [one for one in _entries(record) if one.get("name") not in given]
        record[SERVERS] = [*kept, *given.values()]

    update_document(mutate, user_id=user_id)


def take_project_server(
    pid: str, name: str, *, user_id: int | None = None
) -> dict[str, Any]:
    """Take a server away from a project and return it."""

    def mutate(document: dict[str, Any]) -> dict[str, Any]:
        record = next((one for one in document["projects"] if one["id"] == pid), {})
        servers = _entries(record)
        found = next((one for one in servers if one.get("name") == name), None)
        if found is None:
            raise NotFoundError(f"The project has no MCP server {name!r}")
        if left := [one for one in servers if one is not found]:
            record[SERVERS] = left
        else:
            record.pop(SERVERS)
        return found

    return update_document(mutate, user_id=user_id)


__all__ = [
    "project_servers",
    "projects_on",
    "put_project_servers",
    "servers_for",
    "take_project_server",
]
