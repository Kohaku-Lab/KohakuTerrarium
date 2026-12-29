"""What changed since a moment in all projects of an account, in a few lines."""

import asyncio
import os
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.catalog import projects
from kohakuterrarium.studio.manage.changed.folders import changed_since
from kohakuterrarium.studio.manage.clock import minute
from kohakuterrarium.studio.manage.views import places_elsewhere, sessions

_WORDS = 80


@dataclass
class Changed:
    """``told`` has a line for each project with something new, ``same`` counts the others.

    ``unknown`` names those of which nobody can tell, with the reason; ``silent`` are
    the machines that cannot be asked now.
    """

    told: list[str] = field(default_factory=list)
    same: int = 0
    unknown: list[str] = field(default_factory=list)
    silent: set[str] = field(default_factory=set)

    def lines(self) -> list[str]:
        """All of it in words, one line each; empty when there is no project."""
        if not (self.told or self.same or self.unknown):
            return []
        lines = list(self.told)
        if self.same:
            which = "the other" if lines or self.unknown else "all"
            lines.append(f"- nothing in {which} {self.same}")
        if self.unknown:
            lines.append(f"- not known: {', '.join(self.unknown)}")
        return lines


async def projects_changed(
    service: Any,
    reach: Reach,
    first: Collection[str],
    since: float,
    earlier: Mapping[str, float],
) -> Changed:
    """What was committed and written after ``since``; the folders ``first`` lead.

    ``earlier`` has the machines of which it is not known since a time before.
    """
    live = places_elsewhere(await sessions(service))
    named = await asyncio.to_thread(_named, reach, live, first)
    here = [path for node, path in named if node == HOST_NODE]
    away: dict[str, list[str]] = {}
    for node, path in named:
        if node != HOST_NODE:
            away.setdefault(node, []).append(path)
    rows = {
        HOST_NODE: await asyncio.to_thread(changed_since, here, since, reach.refuses),
        **await _changed_elsewhere(as_engine(service), away, since, earlier),
    }
    return _in_words(named, rows, earlier)


async def _changed_elsewhere(
    engine: Any,
    away: Mapping[str, list[str]],
    since: float,
    earlier: Mapping[str, float],
) -> dict[str, list[dict[str, Any]] | None]:
    by_time: dict[float, dict[str, list[str]]] = {}
    for node, folders in away.items():
        by_time.setdefault(earlier.get(node, since), {})[node] = folders
    found = await asyncio.gather(
        *(link.changed(engine, folders, at) for at, folders in by_time.items())
    )
    return {node: rows for one in found for node, rows in one.items()}


def _named(
    reach: Reach, live: Iterable[tuple[str, str]], first: Iterable[str]
) -> dict[tuple[str, str], str]:
    """Machine and folder of each project, with its name."""
    known = {}
    for row in projects(reach, live):
        node = row["node"] or HOST_NODE
        known[node, _same(node, row["path"])] = (row["path"], row["name"])
    found = {}
    for path in first:
        path = str(Path(path))
        _, name = known.pop((HOST_NODE, _same(HOST_NODE, path)), ("", Path(path).name))
        found[HOST_NODE, path] = name or path
    found |= {(node, path): name for (node, _), (path, name) in known.items()}
    return found


def _same(node: str, path: str) -> str:
    return os.path.normcase(os.path.normpath(path)) if node == HOST_NODE else path


def _in_words(
    named: Mapping[tuple[str, str], str],
    rows: Mapping[str, list[dict[str, Any]] | None],
    earlier: Mapping[str, float],
) -> Changed:
    changed = Changed()
    by_path = {
        (node, row["path"]): row for node, found in rows.items() for row in found or ()
    }
    for (node, path), name in named.items():
        on = "" if node == HOST_NODE else f" on {node}"
        if rows.get(node) is None:
            changed.silent.add(node)
            changed.unknown.append(f"{name}{on} (cannot be asked now)")
        elif (row := by_path.get((node, path))) is None:
            continue
        elif row["branches"] or row["files"]:
            at = f", since {minute(earlier[node])}" if node in earlier else ""
            changed.told.append(f"- {name}{on} ({path}){at}: {_what(row)}")
        elif row["whole"]:
            changed.same += 1
        else:
            changed.unknown.append(f"{name}{on} (too much in {path})")
    return changed


def _what(row: Mapping[str, Any]) -> str:
    said = []
    for branch, steps, words in row["branches"]:
        words = words if len(words) <= _WORDS else f"{words[:_WORDS]}…"
        count = f"{steps} commits, the last " if steps > 1 else ""
        said.append(f'{branch}: {count}"{words}"')
    if row["files"]:
        names = [f"{name} ({minute(at)[5:]})" for at, name in row["files"]]
        if row["more"]:
            least = "" if row["whole"] else "at least "
            names.append(f"{least}{row['more']} more")
        said.append(f"written {', '.join(names)}")
    return "; ".join(said)


__all__ = ["Changed", "projects_changed"]
