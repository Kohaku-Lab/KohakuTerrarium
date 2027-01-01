"""Which installed creatures and terrariums name an MCP server.

The API exposes these results in the MCP settings view. The scan is synchronous
and I/O-bound; asynchronous callers should offload it to a worker thread.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# The folder of a package and the config file for each kind.
_PLACES = {
    "creature": ("creatures", ("config.yaml", "config.yml", "agent.yaml")),
    "terrarium": ("terrariums", ("terrarium.yaml", "terrarium.yml")),
}


def _configs(root: Path, kind: str) -> Iterator[tuple[Path, dict[str, Any]]]:
    """The readable configs of ``kind`` in the package at ``root``."""
    folder, file_names = _PLACES[kind]
    if not (root / folder).is_dir():
        return
    for entry in sorted((root / folder).iterdir()):
        path = next((entry / n for n in file_names if (entry / n).is_file()), None)
        if path is None:
            continue
        try:
            data = yaml.safe_load(read_all(path, encoding="utf-8"))
        except (OSError, ValueError, yaml.YAMLError) as e:
            logger.warning("mcp_usage: scan parse failed", path=str(path), error=str(e))
            continue
        if isinstance(data, dict):
            yield path, data


def _references_server(config: dict[str, Any], server_name: str) -> bool:
    """Return whether a config references the named MCP server.

    The canonical top-level ``mcp_servers`` list and legacy
    ``tools.mcp_servers`` list accept either names or mappings with ``name``.
    """
    candidates: list[Any] = []
    top = config.get("mcp_servers")
    if isinstance(top, list):
        candidates.extend(top)
    tools = config.get("tools")
    if isinstance(tools, dict):
        nested = tools.get("mcp_servers")
        if isinstance(nested, list):
            candidates.extend(nested)
    for entry in candidates:
        if isinstance(entry, str) and entry == server_name:
            return True
        if isinstance(entry, dict) and entry.get("name") == server_name:
            return entry.get("enabled") is not False
    return False


def _members(recipe: dict[str, Any]) -> list[dict[str, Any]]:
    """The creatures that a terrarium recipe describes, its root included."""
    listed = recipe.get("creatures")
    members = [*listed] if isinstance(listed, list) else []
    return [one for one in (*members, recipe.get("root")) if isinstance(one, dict)]


def find_creatures_using_server(server_name: str) -> list[dict[str, str]]:
    """The creatures and terrariums of every package that name an MCP server.

    Packages installed as a link and the local project count too.
    """
    refs: dict[str, dict[str, str]] = {}
    for package in list_packages():
        for kind in _PLACES:
            for path, config in _configs(Path(package["path"]), kind):
                parts = [config]
                if kind == "terrarium":
                    config = config.get("terrarium") or config
                    parts = [config, *_members(config)]
                if any(_references_server(part, server_name) for part in parts):
                    name = str(config.get("name") or path.parent.name)
                    refs[str(path.resolve())] = {
                        "name": name,
                        "kind": kind,
                        "path": str(path),
                    }
    return sorted(refs.values(), key=lambda ref: (ref["kind"], ref["name"]))


__all__ = ["find_creatures_using_server"]
