"""What a manager can start, and the folders it can start it in."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.catalog.packages.scan import (
    scan_creatures_in_dirs,
    scan_terrariums_in_dirs,
)
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.persistence.projects import build_view
from kohakuterrarium.studio.persistence.session_index import SessionIndex
from kohakuterrarium.studio.persistence.session_index.current import current_index
from kohakuterrarium.studio.persistence.session_index.joined import (
    JoinedIndex,
    as_one_index,
)

_GEMS = Path(__file__).resolve().parent.parent / "gems"
# What a Gems is made of, and what works in a session that a manager starts, where nobody
# names another creature.
OWN_KIND, WORKER_KIND = _GEMS / "creature", _GEMS / "worker"
TEAM_FILES = ("terrarium.yaml", "terrarium.yml")


@dataclass(frozen=True)
class Startable:
    """A creature or a team, by the name a manager writes."""

    name: str
    ref: str
    is_team: bool
    description: str = ""


def startables() -> list[Startable]:
    """Every installed creature and team (requires blocking)."""
    found = [(entry, False) for entry in scan_creatures_in_dirs([])]
    found += [(entry, True) for entry in scan_terrariums_in_dirs([])]
    return [
        Startable(e["name"], str(e["path"]), team, str(e.get("description") or ""))
        for e, team in found
    ]


def find_startable(name: str, reach: Reach) -> Startable:
    """The creature or team ``name``: a name of the catalog, a ref or a folder."""
    known = startables()
    for fits in (
        lambda s: name in (s.ref, s.ref.removeprefix("@")),
        lambda s: s.name == name,
    ):
        found = [entry for entry in known if fits(entry)]
        if len(found) > 1:
            refs = ", ".join(entry.ref for entry in found)
            raise InvalidRequestError(f"More than one is called {name!r}: {refs}")
        if found:
            return found[0]
    folder = Path(name).expanduser()
    if name.startswith("@") or not folder.is_dir() or reach.refuses(name):
        raise InvalidRequestError(
            f"There is no creature or team {name!r}. kt_look at='catalog' lists them"
        )
    team = any((folder / file).is_file() for file in TEAM_FILES)
    return Startable(folder.name, str(folder), team)


def saved_sessions(reach: Reach) -> SessionIndex | JoinedIndex:
    """The saved sessions of the account as they are now (requires blocking)."""
    found = []
    for folder in reach.session_dirs:
        found.append((current_index(folder), None))
    return as_one_index(*found)


def projects(
    reach: Reach, live: Iterable[tuple[str, str]] = ()
) -> list[dict[str, Any]]:
    """The projects of the account, latest first (requires blocking).

    ``live`` holds machine and folder of sessions that run elsewhere.
    """
    index = saved_sessions(reach)
    view = build_view(index, user_id=reach.user_id, live=live, strict=False)
    return view.projects()


def find_folder(
    project: str,
    reach: Reach,
    machine: str = "",
    live: Iterable[tuple[str, str]] = (),
) -> tuple[str, str]:
    """The folder of a project, by its name, its id or its path, and its machine.

    ``machine`` leaves only the projects of that one. A folder of another machine is
    given back unseen. ``live`` as for :func:`projects`.
    """
    named = [
        (row["path"], row["node"] or HOST_NODE)
        for row in projects(reach, live)
        if project in (row["name"], row["id"], row["path"])
    ]
    named = [one for one in named if machine in ("", one[1])]
    if named:
        return min(named, key=lambda one: one[1] != HOST_NODE)
    if machine not in ("", HOST_NODE):
        if PurePosixPath(project).is_absolute() or PureWindowsPath(project).drive:
            return project, machine
        raise InvalidRequestError(
            f"There is no project {project!r} on {machine}; a folder needs its full "
            "path there"
        )
    folder = Path(project).expanduser()
    if reach.refuses(project) or not folder.is_absolute() or not folder.is_dir():
        raise InvalidRequestError(
            f"There is no project or folder {project!r}. kt_look at='projects' "
            "lists the projects; a folder needs its full path"
        )
    return str(folder), HOST_NODE


__all__ = [
    "OWN_KIND",
    "WORKER_KIND",
    "Startable",
    "find_folder",
    "find_startable",
    "projects",
    "saved_sessions",
    "startables",
]
