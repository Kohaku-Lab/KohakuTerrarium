"""Project membership: which project every session folder belongs to.

Candidate roots are the saved projects plus every distinct session folder. A
folder is its own *found* project only when no saved project and no other
distinct folder on the same node contains it. A session belongs to the
deepest project whose folder is its folder or an ancestor of it on the same
node; a session with no folder is unassigned.
"""

import os
import re
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.config.creature_servers import is_switch
from kohakuterrarium.studio.persistence.projects.paths import (
    LOCAL_NODE,
    ancestors,
    default_name,
    name_of_node,
    normalize_node,
    normalize_path,
    project_id,
    public_node,
)
from kohakuterrarium.studio.persistence.projects.store import SERVERS

UNASSIGNED = "none"

Location = tuple[str, str]


@dataclass
class _Counts:
    session_count: int = 0
    running_count: int = 0
    last_active: str = ""

    def add_sessions(self, count: int, last_active: str) -> None:
        self.session_count += count
        if last_active > self.last_active:
            self.last_active = last_active

    def public_counts(self) -> dict[str, Any]:
        """The numbers of a list; a running session counts before it is saved."""
        return {
            "session_count": max(self.session_count, self.running_count),
            "running_count": self.running_count,
            "last_active": self.last_active or None,
        }


@dataclass
class ProjectRoot(_Counts):
    """One project (saved or found) with its session tallies."""

    id: str = ""
    node: str = LOCAL_NODE
    key: str = ""
    path: str = ""
    record: dict[str, Any] | None = field(default=None)
    # Folders above that tell it from others of its name, empty when none has it.
    above: str = ""

    @property
    def saved(self) -> bool:
        return self.record is not None and not self.record.get("discovered")

    @property
    def name(self) -> str:
        raw = (self.record or {}).get("name")
        custom = raw.strip() if isinstance(raw, str) else ""
        return custom or default_name(self.path, self.node)

    def to_public(self) -> dict[str, Any]:
        """The API project object."""
        record = self.record or {}
        servers = record.get(SERVERS) or ()
        count = sum(not is_switch(one) for one in servers)
        return {
            "id": self.id,
            "path": self.path,
            "node": public_node(self.node),
            "name": self.name,
            "above": self.above,
            "pinned": bool(record.get("pinned")),
            "hidden": bool(record.get("hidden")),
            "saved": self.saved,
            "exists": os.path.isdir(self.path) if self.node == LOCAL_NODE else None,
            **({"mcp_servers": count} if servers else {}),
            **self.public_counts(),
        }

    @property
    def position(self) -> int | None:
        position = (self.record or {}).get("position")
        return position if type(position) is int else None

    def ref(self) -> dict[str, str]:
        """The short ``{"id", "name", "above"}`` form attached to session rows."""
        return {"id": self.id, "name": self.name, "above": self.above}


def tell_apart(roots: Iterable[ProjectRoot]) -> None:
    """Give projects of one name the folders above that differ, as few as will do.

    Those of the same path on several machines get the name of the machine.
    """
    by_name: dict[str, list[ProjectRoot]] = defaultdict(list)
    for root in roots:
        by_name[root.name.casefold()].append(root)
    for same in by_name.values():
        if len(same) == 1:
            continue
        above = [_folders_above(root) for root in same]
        most = max(map(len, above))
        for root, folders in zip(same, above, strict=True):
            count = 1
            while count < most and _shared(folders, above, count):
                count += 1
            if _shared(folders, above, count) and root.node != LOCAL_NODE:
                root.above = name_of_node(root.node)
            else:
                root.above = "/".join(folders[-count:])


def _folders_above(root: ProjectRoot) -> list[str]:
    """The folders around a project, the outermost first."""
    return [part for part in re.split(r"[\\/]+", root.path) if part][:-1]


def _shared(folders: list[str], above: list[list[str]], count: int) -> bool:
    """Whether another project ends in the same ``count`` folders."""
    return sum(other[-count:] == folders[-count:] for other in above) > 1


def sort_projects(projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort by pin group, with automatic order before durable positions."""
    ordered = sorted(projects, key=lambda p: (p["name"].casefold(), p["id"]))
    ordered.sort(key=lambda p: p["last_active"] or "", reverse=True)
    ordered.sort(key=lambda p: (not p["pinned"], p.get("position", float("-inf"))))
    return ordered


def legacy_order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    automatic = [p for p in rows if "position" not in p]
    automatic.sort(key=lambda p: (p["name"].casefold(), p["id"]))
    automatic.sort(key=lambda p: p["last_active"] or "", reverse=True)
    positioned = sorted(
        (p for p in rows if "position" in p),
        key=lambda p: (p["node"] or "", p["position"], p["id"]),
    )
    return sorted(automatic + positioned, key=lambda p: not p["pinned"])


class ProjectView:
    """Projects and session membership computed from one snapshot.

    ``groups`` maps each raw ``(node_id, pwd)`` pair of the session index to
    ``(session_count, latest last_active)``; ``away`` has the same of the sessions put
    away, which are not counted. ``live`` lists the raw
    ``(node_id, pwd)`` of every running session. A folder of this host below one of
    ``no_projects`` is never a found project.
    """

    def __init__(
        self,
        records: Iterable[dict[str, Any]],
        groups: Mapping[Location, tuple[int, str]],
        live: Iterable[tuple[str | None, str | None]] = (),
        no_projects: Iterable[str] = (),
        away: Mapping[Location, tuple[int, str]] | None = None,
    ) -> None:
        self._no_projects = {normalize_path(p, LOCAL_NODE)[1] for p in no_projects}
        self._discovered = {r["id"]: r for r in records if r.get("discovered")}
        self._roots: dict[Location, ProjectRoot] = {}
        self._by_id: dict[str, ProjectRoot] = {}
        self._resolved: dict[Location, ProjectRoot | None] = {}
        self._locations: dict[str | None, set[Location]] = defaultdict(set)
        self._groups = groups
        self.unassigned = _Counts()
        live_pairs = [(str(n or ""), str(p or "")) for n, p in live]
        for record in records:
            if not record.get("discovered"):
                self._add_saved(record)
        self._add_found(sorted(groups) + live_pairs)
        for raw, (count, last_active) in groups.items():
            root = self.resolve(*raw)
            count -= (away or {}).get(raw, (0, ""))[0]
            (root or self.unassigned).add_sessions(int(count), str(last_active))
            self._locations[root.id if root else None].add(raw)
        for raw in live_pairs:
            root = self.resolve(*raw)
            (root or self.unassigned).running_count += 1
        tell_apart(self._roots.values())

    def _add_saved(self, record: dict[str, Any]) -> None:
        node = normalize_node(record.get("node"))
        path, key = normalize_path(record["path"], node)
        if (node, key) in self._roots:
            return
        root = ProjectRoot(
            id=project_id(node, key), node=node, key=key, path=path, record=record
        )
        self._roots[(node, key)] = root
        self._by_id[root.id] = root

    def _add_found(self, raw_pairs: list[Location]) -> None:
        saved = set(self._roots)
        distinct: dict[Location, str] = {}
        for raw_node, raw_pwd in raw_pairs:
            node = normalize_node(raw_node)
            path, key = normalize_path(raw_pwd, node)
            if key and not self._is_left_out(node, key):
                distinct.setdefault((node, key), path)
        for (node, key), path in distinct.items():
            if (node, key) in saved:
                continue
            if any(
                (node, parent) in saved or (node, parent) in distinct
                for parent in ancestors(key, node)
            ):
                continue
            pid = project_id(node, key)
            root = ProjectRoot(
                id=pid, node=node, key=key, path=path, record=self._discovered.get(pid)
            )
            self._roots[(node, key)] = root
            self._by_id[root.id] = root

    def _is_left_out(self, node: str, key: str) -> bool:
        return node == LOCAL_NODE and not self._no_projects.isdisjoint(
            [key, *ancestors(key, node)]
        )

    def resolve(self, raw_node: str | None, raw_pwd: str | None) -> ProjectRoot | None:
        """The deepest project containing a raw ``(node_id, pwd)``, or ``None``."""
        raw = (str(raw_node or ""), str(raw_pwd or ""))
        if raw in self._resolved:
            return self._resolved[raw]
        node = normalize_node(raw[0])
        _, key = normalize_path(raw[1], node)
        found = None
        if key:
            for candidate in [key, *ancestors(key, node)]:
                found = self._roots.get((node, candidate))
                if found is not None:
                    break
        self._resolved[raw] = found
        return found

    def latest_folders(self, node: str) -> Iterator[str]:
        """The folders of projects that sessions on ``node`` worked in, the last first."""
        worked = sorted(self._groups.items(), key=lambda one: one[1][1], reverse=True)
        for raw, _ in worked:
            if normalize_node(raw[0]) == node and self.resolve(*raw) is not None:
                yield normalize_path(raw[1], node)[0]

    def get(self, project_id_: str) -> ProjectRoot | None:
        return self._by_id.get(project_id_)

    def ref_for(self, raw_node: str | None, raw_pwd: str | None) -> Any:
        """``{"id", "name"}`` of a session's project, or ``None``."""
        root = self.resolve(raw_node, raw_pwd)
        return root.ref() if root is not None else None

    def locations_for(self, project: str) -> set[Location]:
        """Raw index ``(node_id, pwd)`` pairs of a project, or of ``"none"``."""
        if project == UNASSIGNED:
            return set(self._locations.get(None, set()))
        return set(self._locations.get(project, set()))

    def projects(
        self, *, include_hidden: bool = False, include_position: bool = False
    ) -> list[dict[str, Any]]:
        """Every project as API objects, sorted for display."""
        rows = []
        for root in self._roots.values():
            row = root.to_public()
            if include_hidden or not row["hidden"]:
                if root.position is not None:
                    row["position"] = root.position
                rows.append(row)
        ordered = sort_projects(rows)
        if not include_position:
            for row in ordered:
                row.pop("position", None)
        return ordered


__all__ = ["UNASSIGNED", "ProjectRoot", "ProjectView", "sort_projects"]
