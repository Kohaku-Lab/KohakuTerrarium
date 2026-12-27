"""The MCP servers that every session of a project has, kept in the record of the project.

They are kept on the machine where the sessions run, as those for every creature are: a
worker has them in a projects file of its own. An entry that names only a server and
whether it is on is about the server of that name for every creature. Whether a folder
belongs to a project says :class:`ProjectView`, as for its sessions.
"""

from collections.abc import Callable, Iterable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.core.config.creature_servers import (
    is_switch,
    servers_of,
)
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.config.mcp_shapes import server_entries
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.mcp.entry.checked import checked_entry
from kohakuterrarium.studio.persistence.projects.membership import ProjectView
from kohakuterrarium.studio.persistence.projects.ops import new_record
from kohakuterrarium.studio.persistence.projects.paths import (
    LOCAL_NODE,
    normalize_node,
    normalize_path,
    project_id,
)
from kohakuterrarium.studio.persistence.projects.store import (
    SERVERS,
    load_document,
    records_in,
    update_document,
)
from kohakuterrarium.utils.moved import follow

_HERE = "at:_host/"
_PLACE = ("id", "path", "node")


def home_of_project(node: str) -> tuple[str, str]:
    """The machine that keeps the servers of a project on ``node``, empty for this one,
    and what that machine calls the node."""
    if not node.startswith("at:"):
        return node, LOCAL_NODE
    home, base = node.removeprefix("at:").split("/", 1)
    return ("", node) if home == "_host" else (home, _HERE + base)


def saved_on(file: Path, machine: str) -> list[dict[str, Any]]:
    """Where the saved projects on the worker ``machine`` are, as it calls the places."""
    found = []
    for one in _saved(records_in(file)):
        home, node = home_of_project(normalize_node(one.get("node")))
        if home == machine:
            found.append({"id": one["id"], "path": one["path"], "node": node or None})
    return found


def servers_for(
    records: Iterable[dict[str, Any]],
    node: str,
    folder: str,
    others: Iterable[dict[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The servers of the project that ``folder`` on ``node`` belongs to. ``others`` are
    saved projects that ``records`` does not know."""
    known = [{k: one.get(k) for k in (*_PLACE, SERVERS)} for one in _saved(records)]
    root = ProjectView([*known, *others], {}).resolve(node, folder)
    return _entries(root.record or {}) if root is not None else []


def list_servers(
    node: str, path: str, *, user_id: int | None = None
) -> list[dict[str, Any]]:
    """The servers of a project and those for every creature, as a list shows them:
    ``name``, ``about`` (the program, or the host of the address), ``source``, ``enabled``.
    """
    document = load_document(user_id, to_show=True)
    own = _entries(_find(document, node, path) or {})
    shared = SimpleNamespace(mcp_registry=load_global_mcp_servers())
    return [
        {
            "name": one.name,
            "about": _about(one.entry),
            "source": one.source,
            "enabled": one.enabled,
        }
        for one in servers_of(shared, project=own).values()
    ]


def put_servers(
    node: str, path: str, *, servers: list[dict[str, Any]], user_id: int | None = None
) -> None:
    """Give every session of a project servers; each replaces one of its name."""
    given = {one["name"]: one for one in map(checked_entry, servers)}

    def change(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        kept = [one for one in entries if one.get("name") not in given]
        return [*kept, *given.values()]

    _change(node, path, change, user_id)


def take_server(node: str, path: str, *, name: str, user_id: int | None = None) -> None:
    """Take a server away from a project."""

    def change(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        left = [one for one in entries if is_switch(one) or one.get("name") != name]
        if len(left) == len(entries):
            raise NotFoundError(f"The project has no MCP server {name!r}")
        return left

    _change(node, path, change, user_id)


def switch_server(
    node: str, path: str, *, name: str, enabled: bool, user_id: int | None = None
) -> None:
    """Turn a server on or off for a project: one of its own, or one for every creature."""
    shared = servers_of(SimpleNamespace(mcp_registry=load_global_mcp_servers()))

    def change(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        others = [one for one in entries if one.get("name") != name]
        mine = [one for one in entries if one.get("name") == name]
        if own := next((one for one in mine if not is_switch(one)), None):
            said = {k: v for k, v in own.items() if k != "enabled"}
            return [*others, said if enabled else {**said, "enabled": False}]
        if name not in shared:
            raise NotFoundError(f"The project has no MCP server {name!r}")
        if shared[name].enabled == enabled:
            return others
        return [*others, {"name": name, "enabled": enabled}]

    _change(node, path, change, user_id)


def save_project(node: str, path: str, *, user_id: int | None = None) -> None:
    """Keep a project in the list, so that the folders below it stay its own."""
    _change(node, path, lambda entries: entries, user_id)


def _change(
    node: str,
    path: str,
    change: Callable[[list[dict[str, Any]]], list[dict[str, Any]]],
    user_id: int | None,
) -> None:
    def mutate(document: dict[str, Any]) -> None:
        record = _find(document, node, path)
        entries = change(_entries(record or {}))
        if record is None:
            shown, key = normalize_path(path, node)
            record = new_record(project_id(node, key), shown, node)
            document["projects"].append(record)
        record.pop("discovered", None)
        record.pop(SERVERS, None)
        if entries:
            record[SERVERS] = entries

    update_document(mutate, user_id=user_id)


def _find(document: dict[str, Any], node: str, path: str) -> dict[str, Any] | None:
    wanted = project_id(node, normalize_path(path, node)[1])
    return next((one for one in document["projects"] if one["id"] == wanted), None)


def _saved(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [one for one in records if not one.get("discovered")]


def _entries(record: dict[str, Any]) -> list[dict[str, Any]]:
    return follow(server_entries(record.get(SERVERS) or []) or [])


def _about(entry: dict[str, Any]) -> str:
    if url := entry.get("url"):
        return urlsplit(str(url)).netloc.rpartition("@")[2]
    return str(entry.get("command") or "")


__all__ = [
    "home_of_project",
    "list_servers",
    "put_servers",
    "save_project",
    "saved_on",
    "servers_for",
    "switch_server",
    "take_server",
]
