"""Project operations shared by the HTTP routes and the Studio façade.

Project operations use the session index and the saved projects of the
current L4 user (``None`` = shared file).
"""

import os
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from functools import partial
from typing import Any

from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
    ProjectsFileError,
)
from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.studio.gems.saved import gems_folder
from kohakuterrarium.studio.persistence.projects.marks import marks_in
from kohakuterrarium.studio.persistence.projects.membership import (
    Location,
    ProjectRoot,
    ProjectView,
    legacy_order,
)
from kohakuterrarium.studio.persistence.projects.paths import (
    LOCAL_NODE,
    normalize_node,
    normalize_path,
    project_id,
    public_node,
)
from kohakuterrarium.studio.persistence.projects.store import (
    load_document,
    update_document,
)
from kohakuterrarium.studio.persistence.session_index.folding import place_of_row
from kohakuterrarium.studio.persistence.session_index.only import Only
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.raising.record import studio_folder
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.look import one_look
from kohakuterrarium.utils.logging import get_logger

practice_folder = deferred("kohakuterrarium.studio.setup.start:practice_folder")

logger = get_logger(__name__)

LiveLocations = Iterable[tuple[str | None, str | None]]


def live_locations(open_rows: Iterable[dict[str, Any]]) -> list[Location]:
    """Raw ``(node, pwd)`` of the running rows of ``/api/sessions/open``.

    A session that a Gem keeps for itself is no work in the project.
    """
    return [
        place_of_row(row)
        for row in open_rows
        if row.get("is_live") and not row.get("kept_by")
    ]


def build_view(
    index: SessionIndex,
    *,
    user_id: int | None = None,
    live: LiveLocations = (),
    strict: bool = True,
) -> ProjectView:
    """Project membership over every indexed session plus running ones.

    With ``strict=False`` an unreadable projects file is logged and treated
    as empty (found projects only) instead of raising.
    """
    try:
        document = load_document(user_id, to_show=True)
        return _viewer(index, live)(document)
    except ProjectsFileError as exc:
        if strict:
            raise
        logger.warning("Saved projects ignored", error=str(exc), path=exc.path)
    return _viewer(index, live)({"projects": []})


def _viewer(
    index: SessionIndex, live: LiveLocations
) -> Callable[[dict[str, Any]], ProjectView]:
    """Makes the view of a projects document over the sessions as they are now.

    The folders in which Gems live, creatures are tried and installed packages are kept
    are no projects.
    """
    made = partial(
        ProjectView,
        groups=index.location_counts(),
        live=tuple(live),
        no_projects=[
            str(packages_dir()),
            *(
                str(place(folder))
                for folder in index.folders
                for place in (gems_folder, studio_folder)
            ),
        ],
    )

    def view_of(document: dict[str, Any]) -> ProjectView:
        hidden = marks_in(document).hidden
        with one_look():
            away = index.location_counts(Only(names=hidden)) if hidden else None
            return made(document["projects"], away=away)

    return view_of


def list_projects(
    index: SessionIndex,
    *,
    user_id: int | None = None,
    live: LiveLocations = (),
    include_hidden: bool = False,
) -> dict[str, Any]:
    """``{"projects": [...], "unassigned": {...}}`` for the projects list."""
    view_of = _viewer(index, live)
    document = load_document(user_id, to_show=True)
    if not document.get("order_initialized"):

        def freeze(doc: dict[str, Any]) -> dict[str, Any]:
            if doc.get("order_initialized"):
                return doc
            _position_projects(doc, view_of)
            return doc

        document = update_document(freeze, user_id=user_id)
    view = view_of(document)
    return {
        "projects": view.projects(include_hidden=include_hidden),
        "unassigned": view.unassigned.public_counts(),
    }


def last_folder(index: SessionIndex, node: str | None = None) -> str:
    """The folder on ``node`` that a session worked in last, "" when there is none.

    One on this host that is gone, or is no project, does not count, nor does the
    practice folder.
    """
    node_id = normalize_node(node)
    practice = normalize_path(str(practice_folder()), LOCAL_NODE)[0]
    for folder in _viewer(index, ())({"projects": []}).latest_folders(node_id):
        here = node_id == LOCAL_NODE
        if not here or (folder != practice and os.path.isdir(folder)):
            return folder
    return ""


def _position_projects(document, view_of) -> ProjectView:
    view = view_of(document)
    rows = view.projects(include_hidden=True, include_position=True)
    if not document.get("order_initialized"):
        batches = [(legacy_order(rows), 0)]
    else:
        batches = []
        for pinned in (True, False):
            group = [row for row in rows if row["pinned"] == pinned]
            new = [row for row in group if row.get("position") is None]
            if new:
                start = min(
                    (
                        row["position"]
                        for row in group
                        if row.get("position") is not None
                    ),
                    default=0,
                )
                batches.append((new, start - len(new)))
    for batch, start in batches:
        for position, row in enumerate(batch, start):
            record = _find_record(document, row["id"])
            if record is None:
                record = new_record(row["id"], row["path"], normalize_node(row["node"]))
                record["discovered"] = True
                document["projects"].append(record)
            record["position"] = position
    document["order_initialized"] = True
    return view_of(document)


def _find_record(document: dict[str, Any], pid: str) -> dict[str, Any] | None:
    return next((r for r in document["projects"] if r.get("id") == pid), None)


def new_record(pid: str, path: str, node: str) -> dict[str, Any]:
    return {
        "id": pid,
        "path": path,
        "node": public_node(node),
        "name": None,
        "pinned": False,
        "hidden": False,
        "added_at": datetime.now(timezone.utc).isoformat(),
    }


def _clean_name(name: Any) -> str | None:
    if name is None:
        return None
    if not isinstance(name, str):
        raise InvalidRequestError("Project name must be text or null")
    return name.strip() or None


def _project_after_write(
    index: SessionIndex, pid: str, user_id: int | None, live: LiveLocations
) -> dict[str, Any]:
    root = build_view(index, user_id=user_id, live=live).get(pid)
    if root is None:
        raise NotFoundError(f"Unknown project: {pid}")
    return root.to_public()


def add_project(
    index: SessionIndex,
    path: str,
    *,
    node: str | None = None,
    name: str | None = None,
    user_id: int | None = None,
    live: LiveLocations = (),
) -> dict[str, Any]:
    """Save the folder ``path`` on ``node`` as a project and return it.

    Adding a folder that is already saved returns that project, renamed when
    ``name`` is given and shown again if it was hidden. A folder on this host
    must be an existing absolute directory.
    """
    node_id = normalize_node(node)
    display, key = normalize_path(str(path or ""), node_id)
    if not key:
        raise InvalidRequestError("A project needs a folder path")
    if node_id == LOCAL_NODE:
        if not os.path.isabs(display):
            raise InvalidRequestError(f"Project folder must be absolute: {display}")
        if not os.path.isdir(display):
            raise InvalidRequestError(f"Folder does not exist on this host: {display}")
    pid = project_id(node_id, key)
    new_name = _clean_name(name)

    def mutate(document: dict[str, Any]) -> None:
        record = _find_record(document, pid)
        if record is None:
            record = new_record(pid, display, node_id)
            document["projects"].append(record)
        record.pop("discovered", None)
        record["hidden"] = False
        if new_name is not None:
            record["name"] = new_name

    update_document(mutate, user_id=user_id)
    return _project_after_write(index, pid, user_id, live)


def update_project(
    index: SessionIndex,
    pid: str,
    changes: dict[str, Any],
    *,
    user_id: int | None = None,
    live: LiveLocations = (),
) -> dict[str, Any]:
    """Apply ``name`` / ``pinned`` / ``hidden`` changes; a found project is saved.

    Only keys present in ``changes`` change; ``name: None`` restores the
    default name (the folder's last segment).
    """
    unknown = sorted(set(changes) - {"name", "pinned", "hidden"})
    if unknown:
        raise InvalidRequestError(f"Unknown project fields: {', '.join(unknown)}")
    root: ProjectRoot | None = build_view(index, user_id=user_id, live=live).get(pid)
    if root is None:
        raise NotFoundError(f"Unknown project: {pid}")
    new_name = _clean_name(changes.get("name"))

    def mutate(document: dict[str, Any]) -> None:
        record = _find_record(document, pid)
        if record is None:
            record = new_record(pid, root.path, root.node)
            document["projects"].append(record)
        record.pop("discovered", None)
        if "name" in changes:
            record["name"] = new_name
        for flag in ("pinned", "hidden"):
            if flag in changes:
                value = bool(changes[flag])
                if flag == "pinned" and value != bool(record.get(flag)):
                    record.pop("position", None)
                record[flag] = value

    update_document(mutate, user_id=user_id)
    return _project_after_write(index, pid, user_id, live)


def reorder_projects(
    index: SessionIndex,
    entries: list[dict[str, Any]],
    *,
    node: str | None = None,
    pinned: bool = False,
    include_hidden: bool = False,
    user_id: int | None = None,
    live: LiveLocations = (),
) -> dict[str, Any]:
    """Save the complete displayed order of a single node and pin group."""
    node_id = normalize_node(node)
    view_of = _viewer(index, live)

    def mutate(document: dict[str, Any]) -> dict[str, Any]:
        view = view_of(document)
        rows = view.projects(include_hidden=True, include_position=True)
        group = [
            row
            for row in rows
            if normalize_node(row["node"]) == node_id and row["pinned"] == pinned
        ]
        expected = {row["id"] for row in group if include_hidden or not row["hidden"]}
        ids = [entry["id"] for entry in entries]
        if len(ids) != len(set(ids)):
            raise InvalidRequestError("Project order contains a duplicate id")
        roots = []
        for entry in entries:
            root = view.get(entry["id"])
            if root is None:
                raise NotFoundError(f"Unknown project: {entry['id']}")
            if root.id not in expected:
                raise InvalidRequestError(
                    "Reorder only one node and pin group at a time"
                )
            if not root.saved:
                entry_node = normalize_node(entry.get("node"))
                _, key = normalize_path(entry.get("path") or "", entry_node)
                if "node" not in entry or (entry_node, key) != (root.node, root.key):
                    raise InvalidRequestError(
                        f"Path and node must match project {root.id}"
                    )
            roots.append(root)
        if set(ids) != expected:
            raise InvalidRequestError(
                "Project order must include the full displayed group"
            )

        view = _position_projects(document, view_of)
        positions = [
            row["position"]
            for row in view.projects(include_hidden=True, include_position=True)
            if row["id"] in expected
        ]
        for root, position in zip(roots, positions):
            record = _find_record(document, root.id)
            record.pop("discovered", None)
            record["position"] = position

        view = view_of(document)
        return {
            "projects": view.projects(include_hidden=include_hidden),
            "unassigned": view.unassigned.public_counts(),
        }

    return update_document(mutate, user_id=user_id)


def _stored_session_order(record: dict[str, Any] | None) -> list[str] | None:
    order = record.get("session_order") if record is not None else None
    return (
        [name for name in order if isinstance(name, str)]
        if isinstance(order, list)
        else None
    )


def _write_session_order(
    index: SessionIndex,
    pid: str,
    order: list[str] | None,
    *,
    user_id: int | None,
    live: LiveLocations,
) -> dict[str, list[str]]:
    def mutate(document: dict[str, Any]) -> dict[str, list[str]]:
        record = _find_record(document, pid)
        if order is None:
            stored = _stored_session_order(record)
            if stored is not None:
                return {"order": stored}
        view = _viewer(index, live)(document)
        root = view.get(pid)
        if root is None:
            raise NotFoundError(f"Unknown project: {pid}")
        if record is None:
            record = new_record(pid, root.path, root.node)
            document["projects"].append(record)
        names = order
        if names is None:
            rows = index.list(
                locations=view.locations_for(pid),
                sort="name",
                order="asc",
                limit=index.count(),
            ).rows
            rows.sort(key=lambda row: row.get("last_active") or "", reverse=True)
            names = [row["name"] for row in rows]
        record.pop("discovered", None)
        record["session_order"] = names
        return {"order": names}

    return update_document(mutate, user_id=user_id)


def get_session_order(
    index: SessionIndex,
    pid: str,
    *,
    user_id: int | None = None,
    live: LiveLocations = (),
) -> dict[str, list[str]]:
    """Return the project's session order, initializing it from saved sessions."""
    stored = _stored_session_order(
        _find_record(load_document(user_id, to_show=True), pid)
    )
    if stored is not None:
        return {"order": stored}
    return _write_session_order(index, pid, None, user_id=user_id, live=live)


def set_session_order(
    index: SessionIndex,
    pid: str,
    order: list[str],
    *,
    user_id: int | None = None,
    live: LiveLocations = (),
) -> dict[str, list[str]]:
    """Save distinct session names, including names not yet in the project."""
    names = list(dict.fromkeys(order))
    return _write_session_order(index, pid, names, user_id=user_id, live=live)


def forget_project(pid: str, *, user_id: int | None = None) -> dict[str, str]:
    """Remove a saved project record; its sessions are untouched."""

    def mutate(document: dict[str, Any]) -> None:
        if _find_record(document, pid) is None:
            raise NotFoundError(f"No saved project: {pid}")
        document["projects"] = [r for r in document["projects"] if r["id"] != pid]

    update_document(mutate, user_id=user_id)
    return {"status": "forgotten", "id": pid}


def session_scope(
    index: SessionIndex, project: str | None, *, user_id: int | None = None
) -> tuple[ProjectView, set[Location] | None]:
    """The membership view plus the index locations ``project`` selects.

    ``project`` is a project id, ``"none"`` for unassigned sessions, or
    empty for no filter (``None`` locations). An unreadable projects file
    leaves found projects only.
    """
    view = build_view(index, user_id=user_id, strict=False)
    return view, (view.locations_for(project) if project else None)


def annotate_rows(view: ProjectView, rows: Iterable[dict[str, Any]]) -> None:
    """Set ``row["project"]`` to ``{"id", "name"}`` or ``None`` on each row."""
    for row in rows:
        row["project"] = view.ref_for(*place_of_row(row))


def annotate_teams(
    view: ProjectView, rows: Iterable[tuple[dict[str, Any], Iterable[Location]]]
) -> None:
    """Set ``row["also_in"]``: the ids of the projects in which the parts of its team on
    other machines work. Each row comes with the raw ``(node_id, pwd)`` of its parts."""
    for row, places in rows:
        home = normalize_node(row.get("node_id"))
        found = [view.ref_for(*at) for at in places if normalize_node(at[0]) != home]
        row["also_in"] = list(dict.fromkeys(one["id"] for one in found if one))


__all__ = [
    "add_project",
    "annotate_rows",
    "annotate_teams",
    "build_view",
    "forget_project",
    "get_session_order",
    "list_projects",
    "live_locations",
    "reorder_projects",
    "session_scope",
    "set_session_order",
    "update_project",
]
