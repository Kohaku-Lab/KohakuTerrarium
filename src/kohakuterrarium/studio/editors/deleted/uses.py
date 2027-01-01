"""Who is built on a creature or a part of a workspace, and what one of them lacks
(requires blocking)."""

from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import find_config_file, resolve_base_config
from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.editors.workspace.manifest import parts_in_file

_PARTS = ("tools", "subagents", "plugins", "triggers")
_PORTS = ("input", "output")


def used_by(
    workspaces: Iterable[Any], kind: str, name: str, place: Path
) -> dict[str, list[str]]:
    """The ``creatures`` and ``teams`` that name ``place``, by the names the page shows.

    The first of ``workspaces`` is the one ``place`` is in.
    """
    first, *others = workspaces
    if kind == "teams":
        return {"creatures": [], "teams": []}
    if kind != "creatures":
        parts = [(kind, name), *parts_in_file(first.root_path, place)]
        users = (one for part in parts for one in first.module_users(*part))
        return {"creatures": [*dict.fromkeys(users)], "teams": []}
    target, creatures, teams = place.resolve(), [], []
    for ws in (first, *others):
        for one in ws.list_creatures():
            base = one.get("base_config")
            if base and base_folder(base, Path(one["path"])) == target:
                creatures.append(one["name"])
        teams += [
            one["name"]
            for one in ws.list_terrariums()
            if str(target) in one["of_creatures"]
        ]
    return {"creatures": creatures, "teams": teams}


def base_folder(ref: Any, folder: Path) -> Path | None:
    """The folder that the creature in ``folder`` calls ``ref``, whether it is there or not."""
    ref = str(ref).strip("\"'")
    try:
        if ref.startswith("@"):
            return resolve_any_path(ref).resolve()
        if ref.startswith("creatures/"):
            return resolve_base_config(ref, folder)
        return (folder / ref).resolve()
    except (OSError, PackageError, ValueError):
        return None


def lacks(data: Mapping[str, Any], folder: Path) -> list[dict[str, str]]:
    """What the config ``data`` of the creature in ``folder`` names and is not there:
    ``{kind, name}`` of the creature it is built on and of parts with a file."""
    found = []
    if (base := data.get("base_config")) and not _is_creature(base, folder):
        found.append({"kind": "creatures", "name": last_of(base)})
    for kind, entry in _written_parts(data):
        module = str(entry.get("module") or "")
        if module.endswith((".py", ".yaml", ".yml")) and not _is_file(module, folder):
            name = str(entry.get("name") or Path(module).stem)
            found.append({"kind": kind, "name": name})
    return found


def team_lacks(members: Iterable[Mapping[str, Any]], folder: Path) -> list[dict]:
    """The same for the ``members`` of the team in ``folder``."""
    refs = [one.get("base_config") or one.get("config") for one in members]
    names = (last_of(ref) for ref in refs if ref and not _is_creature(ref, folder))
    return [{"kind": "creatures", "name": one} for one in dict.fromkeys(names)]


def last_of(ref: Any) -> str:
    """The name of a creature at the end of what a config calls it."""
    return str(ref).strip("\"'").replace("\\", "/").rstrip("/").rpartition("/")[2]


def _is_creature(ref: Any, folder: Path) -> bool:
    place = base_folder(ref, folder)
    if place is None:
        return False
    return place.is_file() or find_config_file(place) is not None


def _is_file(module: str, folder: Path) -> bool:
    try:
        return (folder / resolve_any_path(module)).is_file()
    except (OSError, PackageError):
        return False


def _written_parts(data: Mapping[str, Any]) -> Iterator[tuple[str, Mapping[str, Any]]]:
    for kind in _PARTS:
        rows = data.get(kind)
        for entry in rows if isinstance(rows, list) else ():
            if isinstance(entry, Mapping):
                yield kind, entry
    for port in _PORTS:
        if isinstance(entry := data.get(port), Mapping):
            yield f"{port}s", entry


__all__ = ["base_folder", "lacks", "last_of", "team_lacks", "used_by"]
