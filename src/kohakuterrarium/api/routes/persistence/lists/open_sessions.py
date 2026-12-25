"""Aggregate live and user-open saved conversations for the application rail."""

import asyncio
import os
from collections.abc import Collection
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.json_response import json_response
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.lists.coming_rows import say_coming
from kohakuterrarium.api.routes.persistence.lists.kept import kept_names
from kohakuterrarium.api.routes.persistence.lists.open_list import (
    OpenList,
    open_list_of,
)
from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    conversation_coordination_key,
    detachable,
    resume_coordinator,
    session_coordination_key,
)
from kohakuterrarium.api.routes.persistence.lists.worker_rows import judge_worker_rows
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.laboratory.node.apart.keeper import NodeStoppedError
from kohakuterrarium.session.files import lasting_path, session_key
from kohakuterrarium.session.resume.staged import sent_name
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.studio.node.sessions.letting_go import let_go
from kohakuterrarium.studio.persistence.given_names import show_given
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.one_resume import one_end
from kohakuterrarium.studio.persistence.projects import (
    annotate_rows,
    build_view,
    live_locations,
)
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.entry import starter_name
from kohakuterrarium.studio.persistence.session_index.exchange import saved_summary
from kohakuterrarium.studio.persistence.session_index.folding import PARTS
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.teams import parts_of
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups, home_member
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.sessions.live.tracking import kept_by
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, times_here
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.utils.file.look import file_key, is_dir, one_look
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
router = Router()


def _called(row: dict[str, Any]) -> dict[str, str]:
    """What the lists call a session by: its title, what it is about, what was said first."""
    keys = ("title", "summary", "summary_source", "preview")
    return {key: str(row.get(key) or "") for key in keys}


def _call_as_saved(rows: list[dict[str, Any]], indexed: dict[str, dict]) -> None:
    """Name the running sessions that did not tell a name by their saved rows.

    One on another machine tells the name of its team or creature like one it was given,
    and what it is about only in what it saves.
    """
    for row in rows:
        away = normalize_node(row["node_id"])
        name = row.get("saved_name") or (row["runtime_id"] if away else "")
        saved = indexed.get(str(name))
        if not saved:
            continue
        if away:
            members = {str(one.get("name") or "") for one in row["creatures"]}
            given = saved.get("title")
            if not given and row["title"] in members | {saved.get("terrarium_name")}:
                row["title"] = ""
            row |= {**_called(saved), "title": row["title"] or str(given or "")}
            row["last_active"] = max(
                row["last_active"], str(saved.get("last_active") or "")
            )
            row["pwd"] = str(saved.get("pwd") or row["pwd"])
            for moving in ("pwd_change_pending", "pwd_change_error"):
                row[moving] = saved.get(moving) or row[moving]
        if not (row["title"] or row["summary"]):
            row.update(_called(saved))
        row["title"] = row["title"] or str(saved.get("title") or "")


def _title_of_team(lead: dict[str, Any], creatures: list[dict[str, Any]]) -> str:
    """What a person or KT called a team over several machines, by its first session.

    One on another machine tells the name of its creature or recipe when it has no other.
    """
    known = {str(one.get("name") or "") for one in creatures}
    name = str(lead.get("name") or "")
    return "" if name in known | {lead.get("terrarium_name")} else name


def _live_rows(
    service: TerrariumService, facts: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, Any]], set[str], set[str]]:
    rows: list[dict[str, Any]] = []
    live_paths: set[str] = set()
    live_conversation_ids: set[str] = set()
    used_ids: set[str] = set()
    groups = cluster_groups(service)
    meta_registry = lifecycle.meta_for(service)

    for listing in lifecycle.list_sessions(service):
        try:
            session = lifecycle.get_session(service, listing.session_id)
        except KeyError:
            continue
        # A team is where its home is, and is saved and opened as its first session.
        home = home_member(service, listing.session_id)
        fact = facts.get(home)
        own = not normalize_node(listing.node_id)
        # One still being resumed, or here only since the facts were asked for: its
        # saved row stands for it.
        if own and (fact is None or fact.get("comes_back")):
            continue
        fact = fact or {}
        meta = fact["meta"] if fact.get("path") else dict(meta_registry.get(home) or {})
        if fact.get("path"):
            key = fact.get("key") or session_key(Path(fact["path"]))
            live_paths.add(key)
        saved_name: str | None = None
        lead = facts.get(listing.session_id) or {}
        lead_meta = meta_registry.get(listing.session_id) or {}
        if lead.get("path"):
            lead_meta = lead["meta"]
            saved_name = normalize_session_stem(Path(lead["path"]))
        elif remote_path := str(lead_meta.get("remote_session_path") or ""):
            saved_name = normalize_session_stem(Path(sent_name(remote_path)))

        # A folded live cluster has one listing but several persisted member
        # files. Suppress each of them from the dormant half of the rail.
        for member_id in groups.get(listing.session_id, {listing.session_id}):
            here = facts.get(member_id) or {}
            if here.get("path"):
                live_paths.add(here.get("key") or session_key(Path(here["path"])))
            member_meta = meta_registry.get(member_id) or {}
            member_path = str(member_meta.get("remote_session_path") or "")
            if member_path:
                live_paths.add(session_key(member_path))
            member_conversation_id = str(member_meta.get("conversation_id") or "")
            if member_conversation_id:
                live_conversation_ids.add(member_conversation_id)

        conversation_id = str(lead_meta.get("conversation_id") or "") or None
        if conversation_id is not None:
            live_conversation_ids.add(conversation_id)
        row_id = conversation_id or saved_name or listing.session_id
        if row_id in used_ids:
            row_id = listing.session_id
        used_ids.add(row_id)
        is_terrarium = (
            meta.get("config_type") == "terrarium"
            or session.has_root
            or len(session.creatures) > 1
        )
        about = saved_summary(meta)
        title = meta.get("name")
        if home != listing.session_id and lead_meta:
            title = _title_of_team(lead_meta, session.creatures)
        movement = fact.get("move")
        pwd = (
            movement["pwd"]
            if movement and movement["pending"]
            else (
                str(meta.get("pwd") or session.pwd or "")
                if movement
                else session.pwd or str(meta.get("pwd") or "")
            )
        )
        rows.append(
            {
                "id": row_id,
                "conversation_id": conversation_id,
                "runtime_id": listing.session_id,
                "saved_name": saved_name,
                **_called(
                    {
                        "title": title,
                        "summary": about["text"],
                        "summary_source": about["source"],
                    }
                ),
                "config_name": session.name,
                "type": "terrarium" if is_terrarium else "creature",
                "status": "running",
                "is_live": True,
                "pwd": pwd,
                "pwd_exists": ((not pwd or is_dir(pwd)) if own else None),
                "pwd_change_pending": bool(movement and movement["pending"]),
                "pwd_change_error": movement["error"] if movement else None,
                "node_id": listing.node_id,
                "creatures": list(session.creatures),
                "last_active": str(meta.get("last_active") or session.created_at or ""),
                # Whoever keeps the session for itself: it is no conversation of the user.
                "kept_by": (
                    kept_by(fact["path"], meta.get("started_by"), key=key)
                    if fact.get("path")
                    else None
                ),
                "started_by": starter_name(meta),
            }
        )
    show_given(rows, "saved_name", "runtime_id")
    return rows, live_paths, live_conversation_ids


def _teams_of_parts(
    service: TerrariumService, live_rows: list[dict[str, Any]]
) -> dict[str, str]:
    """Saved session -> the running team it is a part of, also while its machine is away."""
    record, mirror = record_of(service), getattr(service, "mirror", None)
    if mirror is None:
        return {}
    return {
        normalize_session_stem(mirror.path_of(member)): row["runtime_id"]
        for row in live_rows
        for member in record.team_of(service, row["runtime_id"]) - {row["runtime_id"]}
    }


def _dormant_row(
    row: dict[str, Any], kept: dict[str, dict[str, str]], teams: dict[str, str]
) -> dict[str, Any]:
    agents = [str(agent) for agent in (row.get("agents") or [])]
    saved_name = str(row.get("name", "") or "")
    present = [{"name": name} for name in row.get("creatures") or ()]
    display_name = name_in_meta({**row, "name": ""}, saved_name, creatures=present)
    conversation_id = str(row.get("conversation_id") or "")
    return {
        "id": conversation_id,
        "conversation_id": conversation_id,
        "runtime_id": None,
        "part_of": teams.get(saved_name),
        "saved_name": saved_name,
        **_called(row),
        "config_name": display_name,
        "type": ("terrarium" if row.get("config_type") == "terrarium" else "creature"),
        "status": str(row.get("status", "") or "paused"),
        "is_live": False,
        "pwd": str(row.get("pwd", "") or ""),
        "pwd_exists": (
            None
            if normalize_node(row.get("node_id"))
            else not row.get("pwd") or is_dir(row["pwd"])
        ),
        "node_id": str(row.get("node_id", "") or "_host"),
        "creatures": [{"name": agent} for agent in agents],
        "parts": row.get("parts") or [],
        "last_active": str(row.get("last_active", "") or ""),
        "pwd_change_pending": row.get("pwd_change_pending", False),
        "pwd_change_error": row.get("pwd_change_error"),
        "kept_by": kept.get(saved_name),
        "started_by": str(row.get("started_by") or ""),
        "questions": row.get("questions") or [],
        "stop_reason": row.get("stop_reason"),
        "stopped_drives": row.get("stopped_drives") or [],
    }


def _end_saved_conversation(path: Path, session_dir: Path) -> None:
    """End every part of the session's team, rolling back partial marker writes.

    None of them comes back by itself any more.
    """
    parts = parts_of(
        path, lambda name: resolve_session_path(name, session_dir, partial=False)
    )
    updated: list[tuple[Path, bool, str]] = []
    try:
        for member_path in [part.path for part in parts if part.path]:
            store = SessionStore(member_path)
            try:
                original_open = bool(store.meta.get("conversation_open"))
                original_status = str(store.meta.get("status") or "running")
                updated.append((member_path, original_open, original_status))
                store.set_conversation_open(False)
                store.update_status("completed")
                store.checkpoint()
            finally:
                store.close(update_status=False)
    except Exception:
        for member_path, original_open, original_status in reversed(updated):
            store = SessionStore(member_path)
            try:
                store.set_conversation_open(original_open)
                store.update_status(original_status)
                store.checkpoint()
            finally:
                store.close(update_status=False)
        raise
    for member_path, _open, _status in updated:
        live_sessions().remove(member_path)


def build_open_session_rows(
    service: TerrariumService, session_dir: Path, facts: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Active rows plus saved rows explicitly marked as open.

    ``facts`` is what :func:`live_facts` tells of the running sessions; their
    files are not opened.
    """
    with one_look():
        return _open_rows(service, Path(session_dir), facts)


def rows_that_run(
    service: TerrariumService, session_dir: Path, facts: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """The running part of :func:`build_open_session_rows`; the index is as fresh."""
    with one_look():
        rows, paths, _ids = _live_rows(service, facts)
        _look_again(Path(session_dir), paths)
    return rows


def running_names(
    service: TerrariumService, facts: dict[str, dict[str, Any]]
) -> set[str]:
    """The saved names of the sessions that run, on every machine."""
    rows, _paths, _ids = _live_rows(service, facts)
    return {str(row["saved_name"]) for row in rows if row["saved_name"]}


def _open_rows(
    service: TerrariumService, session_dir: Path, facts: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    live_rows, live_paths, live_conversation_ids = _live_rows(service, facts)
    used_ids = {str(row["id"]) for row in live_rows}
    groups = cluster_groups(service)
    live_saved_names: set[str] = set()
    for row in live_rows:
        runtime_id = str(row.get("runtime_id") or "")
        if runtime_id:
            live_saved_names.update(groups.get(runtime_id, {runtime_id}))
        saved_name = str(row.get("saved_name") or "")
        if saved_name:
            live_saved_names.add(saved_name)

    index = _look_again(session_dir, live_paths)
    folder = file_key(session_dir)
    waiting: list[dict[str, Any]] = []
    kept = kept_names(session_dir, but=live_paths)
    entries = index.stored()
    _call_as_saved(live_rows, {str(one.get("name") or ""): one for one in entries})
    for indexed in entries:
        if indexed.get("conversation_open") is not True:
            continue
        if indexed.get("status") == "completed":
            continue
        saved_name = str(indexed.get("name", "") or "")
        conversation_id = str(indexed.get("conversation_id") or "")
        if not saved_name or not conversation_id:
            continue
        if saved_name in live_saved_names:
            continue
        if conversation_id in live_conversation_ids:
            continue
        filename = lasting_path(os.path.normcase(str(indexed.get("filename") or "")))
        if live_paths & {
            os.path.join(folder, filename),
            os.path.join(folder, "mirror", filename),
        }:
            continue
        waiting.append(indexed)
    teams = _teams_of_parts(service, live_rows)
    dormant_rows: list[dict[str, Any]] = []
    for indexed in index.as_one(waiting):
        row = _dormant_row(indexed, kept, teams)
        if row["id"] in used_ids:
            continue
        used_ids.add(str(row["id"]))
        dormant_rows.append(row)

    show_given(dormant_rows, "saved_name")
    rows = live_rows + dormant_rows
    rows.sort(key=lambda row: str(row.get("last_active", "")), reverse=True)
    return rows


@router.post("/open/{conversation_id}/end")
@detachable
async def end_open_conversation(
    conversation_id: str,
    service: TerrariumService = Depends(get_service),
    session_dir: Path = Depends(resolve_request_session_dir),
) -> dict[str, Any]:
    """End a live or dormant conversation without implicitly resuming it.

    One that is just starting, being resumed or coming back ends at once.
    """

    async def find() -> dict[str, Any] | None:
        rows = await asyncio.to_thread(
            build_open_session_rows, service, session_dir, await live_facts(service)
        )
        return next(
            (
                item
                for item in rows
                if (item.get("conversation_id") or item.get("id")) == conversation_id
            ),
            None,
        )

    row = await find()
    if row is None:
        raise HTTPException(status_code=404, detail="open conversation not found")

    saved_name = str(row.get("saved_name") or "")
    path = (
        resolve_session_path_in(saved_name, session_dir=session_dir)
        if saved_name
        else None
    )
    coordination_key = (
        conversation_coordination_key(conversation_id, session_dir)
        if row.get("conversation_id")
        else (
            await asyncio.to_thread(session_coordination_key, path, session_dir)
            if path is not None
            else conversation_coordination_key(conversation_id, session_dir)
        )
    )

    ended = {"status": "ended", "conversation_id": conversation_id, "waiting": []}

    async def _end() -> dict[str, Any]:
        """End it as it runs, or as it is saved once nobody starts or resumes it."""
        if row.get("runtime_id"):
            with suppress(KeyError):  # it stopped, or never came to run
                return await _end_now(row)
        files = () if path is None else (path,)
        async with one_end(*files, how="ended"):
            with suppress(NodeStoppedError):  # nothing runs then
                await let_go(service, files, how="ended")
            left = await find()
            if left is None and not (path and await asyncio.to_thread(path.is_file)):
                return ended  # it had only begun to start
            return await _end_now(left or {**row, "runtime_id": None})

    async def _end_now(row: dict[str, Any]) -> dict[str, Any]:
        if row.get("runtime_id"):
            waiting = await lifecycle.end_session(service, str(row["runtime_id"]))
            return {**ended, "waiting": waiting}
        # A session of a machine that is away is saved under the id it runs by there.
        if waiting := lifecycle.end_absent_part(service, saved_name):
            return {**ended, "waiting": waiting}

        path = resolve_session_path_in(saved_name, session_dir=session_dir)
        if path is None:
            raise HTTPException(status_code=404, detail="saved conversation not found")
        await asyncio.to_thread(_end_saved_conversation, path, session_dir)
        parts = {str(part["name"]) for part in row.get("parts") or ()}
        record_of(service).returns.settle_graphs({saved_name, *parts})
        await run_in_persistence_executor(_look_again, session_dir)
        return ended

    try:
        return await resume_coordinator.run(
            coordination_key,
            _end,
            intent=f"end:{conversation_id}",
            ends=True,
        )
    except RuntimeError as exc:
        if "conflicting resume request" in str(exc):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise


def _look_again(session_dir: Path, running: Collection[str] = ()) -> SessionIndex:
    """The index, brought up to what the files say now but those of ``running``."""
    index = get_session_index_default(session_dir)
    reconcile_guarded(session_dir, index, full_rescan=False, running=running)
    return index


def build_open_rows_with_projects(
    service: TerrariumService,
    folders: SessionFolders,
    facts: dict[str, dict[str, Any]],
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    """Open rows, each with ``project`` (``{"id", "name"}`` or ``None``)."""
    with one_look():
        rows = build_open_session_rows(service, folders.own, facts)
        view = build_view(
            folders.index(),
            user_id=user_id,
            live=live_locations(rows),
            strict=False,
        )
        annotate_rows(view, rows)
    return rows


def build_running_rows(
    service: TerrariumService,
    folders: SessionFolders,
    facts: dict[str, dict[str, Any]],
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    """The rows of what runs, with their projects; waits for no look at the files."""
    with one_look():
        rows, _paths, _ids = _live_rows(service, facts)
        rows.sort(key=lambda row: str(row.get("last_active", "")), reverse=True)
        view = build_view(
            folders.index(ready=False),
            user_id=user_id,
            live=live_locations(rows),
            strict=False,
        )
        annotate_rows(view, rows)
    return rows


def _fold_turn(turns: list[dict | None]) -> dict | None:
    if not turns or None in turns:
        return None
    for state in ("running", "waiting"):
        active = [turn for turn in turns if turn["state"] == state]
        if active:
            return min(active, key=lambda turn: turn["started_at"] or "\uffff")
    priority = {
        "idle": 0,
        "completed": 1,
        "interrupted": 2,
        "stopped": 3,
        "failed": 4,
    }
    terminal = max(
        turns,
        key=lambda turn: (turn["ended_at"] or "", priority.get(turn["state"], -1)),
    )
    return terminal if terminal["state"] in priority else None


async def _node_turns(
    service: TerrariumService, node: str | None = None
) -> dict[str, list]:
    by_graph: dict[str, list] = {}
    try:
        worker = service if node is None else service.service_for(node)
        creatures = await asyncio.wait_for(worker.list_creatures(), 1.0)
    except Exception:
        return by_graph
    ahead = clock_ahead(service, node) if node else 0.0
    for creature in creatures:
        turn = creature.turn
        by_graph.setdefault(creature.graph_id, []).append(
            times_here(
                {
                    **turn,
                    "creature": creature.name,
                    "stopped_drives": creature.stopped_drives,
                },
                ahead,
            )
            if turn is not None
            else None
        )
    return by_graph


async def _attach_turns(service: TerrariumService, rows: list[dict]) -> None:
    """Add each live row's ``turn``, the creatures ``waiting`` for a person, what
    they ask (``asks``), all open ``questions`` of the tool ``ask``, the
    ``stopped_drives`` that need the user and when a person last asked one of the
    creatures for something (``asked_at``)."""
    live = [row for row in rows if row["is_live"]]
    if not live:
        return
    if callable(getattr(service, "service_for", None)):
        groups = cluster_groups(service)
        locations = {
            graph: node
            for link in getattr(service, "_cluster_links", ())
            for node, graph in link
        }
        for row in live:
            locations.setdefault(row["runtime_id"], row["node_id"])
        members = [groups.get(row["runtime_id"], {row["runtime_id"]}) for row in live]
        nodes = tuple({locations[graph] for group in members for graph in group})
        snapshots = dict(
            zip(
                nodes,
                await asyncio.gather(*(_node_turns(service, node) for node in nodes)),
            )
        )
        by_row = [
            [
                turn
                for graph in group
                for turn in snapshots[locations[graph]].get(graph, [None])
            ]
            for group in members
        ]
    else:
        snapshot = await _node_turns(service)
        by_row = [snapshot.get(row["runtime_id"], []) for row in live]
    now = datetime.now(timezone.utc).isoformat()
    for row, turns in zip(live, by_row):
        turn = _fold_turn(turns)
        row["turn"] = {**turn, "now": now} if turn is not None else None
        waiting = [turn for turn in turns if turn and turn["state"] == "waiting"]
        row["waiting"] = [turn["creature"] for turn in waiting]
        row["asks"] = [
            {"creature": turn["creature"], **turn["ask"]}
            for turn in waiting
            if turn.get("ask")
        ]
        row["questions"] = [
            {"creature": turn["creature"], **question}
            for turn in turns
            for question in (turn or {}).get("questions") or ()
        ]
        row["stopped_drives"] = [
            {"creature": turn["creature"], **drive}
            for turn in turns
            for drive in (turn or {}).get("stopped_drives") or ()
        ]
        asked = [turn["asked_at"] for turn in turns if turn and turn.get("asked_at")]
        row["asked_at"] = max(asked, default=None)
        if row["turn"] is not None:
            for key in ("ask", "questions", "stopped_drives", "asked_at"):
                row["turn"].pop(key, None)


def _is_waking(service: TerrariumService) -> bool:
    """Whether the process of this computer has yet to say what its sessions are at."""
    directory = directory_of(service)
    return directory is not None and not directory.is_current


def _take_from_files(
    service: TerrariumService,
    session_dir: Path,
    facts: dict[str, dict[str, Any]],
    rows: list[dict],
) -> None:
    """Give the running rows the questions and stopped Drives that their files note,
    and leave out those that were ended meanwhile."""
    names = {
        graph: normalize_session_stem(Path(fact["path"]))
        for graph, fact in facts.items()
        if fact.get("path")
    }
    if not names:
        return
    saved = {str(one.get("name")): one for one in _look_again(session_dir).stored()}
    groups = cluster_groups(service)
    for row in [row for row in rows if row["is_live"]]:
        members = groups.get(row["runtime_id"], {row["runtime_id"]})
        noted = [found for one in members if (found := saved.get(names.get(one, "")))]
        if noted and all(
            one.get("status") == "completed" and one.get("conversation_open") is False
            for one in noted
        ):
            rows.remove(row)
            continue
        for key, known_by in (("questions", "id"), ("stopped_drives", "drive_id")):
            there = {one[known_by] for one in row[key]}
            row[key] += [
                one
                for part in noted
                for one in part.get(key) or ()
                if one[known_by] not in there
            ]


async def _say_what_waits(
    app: Any, service: TerrariumService, folders: SessionFolders, rows: list[dict]
) -> None:
    """Judge the ``stop_reason`` of the rows that do not run as the saved list does.

    One that did not come back gets ``return_failed`` too. One whose machine is away
    (``is_away``), also one that its user stopped, has nothing for the user to decide.
    """
    waiting = [row for row in rows if not row["is_live"]]
    judged = [
        {
            "name": row["saved_name"],
            "node_id": row["node_id"],
            "stop_reason": row["stop_reason"],
            PARTS: row["parts"],
        }
        for row in waiting
    ]
    judge_worker_rows(judged, service, getattr(service, "mirror", None))
    if app is not None:
        await run_in_persistence_executor(say_coming, app, folders, judged)
    listed = record_of(service).listed
    for row, found in zip(waiting, judged):
        row["stop_reason"] = found["stop_reason"]
        row["return_failed"] = found.get("return_failed")
        node = normalize_node(row["node_id"])
        row["is_away"] = bool(node) and node not in listed
        if row["is_away"]:
            # Nothing there can be answered or decided until its machine is back.
            row["questions"], row["stopped_drives"] = [], []


def _leave_out_absent(service: TerrariumService, rows: list[dict]) -> None:
    """What was asked on a machine that is away can be answered only once it is back."""
    here = record_of(service).listed
    for row in rows:
        if not row["is_live"] and row["node_id"] not in ("_host", *here):
            row["questions"], row["stopped_drives"] = [], []


async def open_session_rows(
    service: TerrariumService,
    folders: SessionFolders,
    user_id: int | None,
    *,
    running: bool = False,
    app: Any = None,
) -> list[dict]:
    """The user's conversations that are live or not ended, with their running turns.

    ``running`` leaves out those that are not live. ``app`` is the server, which
    knows what it still brings back after a restart.
    """
    is_waking, facts = _is_waking(service), await live_facts(service)
    rows = await run_in_persistence_executor(
        build_running_rows if running else build_open_rows_with_projects,
        service,
        folders,
        facts,
        user_id,
    )
    await _say_what_waits(app, service, folders, rows)
    _leave_out_absent(service, rows)
    try:
        await _attach_turns(service, rows)
    except Exception:
        logger.warning("Failed to attach open session turns", exc_info=True)
        for row in rows:
            if row["is_live"]:
                row["turn"], row["waiting"], row["asks"] = None, [], []
                row["questions"], row["stopped_drives"] = [], []
                row["asked_at"] = None
    if is_waking:
        await run_in_persistence_executor(
            _take_from_files, service, folders.own, facts, rows
        )
    for row in rows:
        row["to_decide"] = _to_decide(row)
    return rows


async def saved_open_rows(
    service: TerrariumService, folders: SessionFolders, user_id: int | None
) -> list[dict]:
    """The user's conversations that are not ended, all as their files say.

    For a node that is asleep: this does not wake it.
    """
    return await run_in_persistence_executor(
        build_open_rows_with_projects, service, folders, {}, user_id
    )


def _to_decide(row: dict[str, Any]) -> int:
    """How much waits for the user in a session: every surface shows this number."""
    held = row.get("waiting") or ()
    asks = {ask["creature"]: ask.get("count") or 1 for ask in row.get("asks") or ()}
    beside = [
        one
        for one in row.get("questions") or ()
        if not (one.get("wait") and one.get("creature") in held)
    ]
    stopped = row.get("stopped_drives") or ()
    return sum(asks.get(name, 1) for name in held) + len(beside) + len(stopped)


def shared_open_list(
    service: TerrariumService, folders: SessionFolders, user_id: int | None
) -> OpenList:
    """The list that all windows of the caller share."""
    seen = tuple((str(folder), owner) for folder, owner in folders.listed())
    return open_list_of(service, (seen, user_id))


async def refreshed_open_list(
    service: TerrariumService,
    folders: SessionFolders,
    user_id: int | None,
    *,
    app: Any = None,
    within: float = 0.0,
) -> OpenList:
    """That list as it is now, or was ``within`` so many seconds."""
    kept = shared_open_list(service, folders, user_id)
    await kept.refresh(
        lambda: open_session_rows(service, folders, user_id, app=app), within=within
    )
    return kept


@router.get("/open")
async def list_open_sessions(
    request: Request,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
    running: bool = False,
    since: str | None = None,
    told: bool = False,
):
    """Return conversations that are live or not explicitly ended by the user.

    ``running=true`` gives only the live ones, also while the saved ones are still
    being read after a start. With ``since``, the ``mark`` of an earlier answer or
    empty, the answer is ``{mark, whole, rows, gone}``: only the rows that differ, all
    of them (``whole``) for a mark that is not known. ``told`` is for who heard of a
    change by the change socket: what that saw is not read again.
    """
    user_id = user.id if user is not None else None
    if since is None or running:
        rows = await open_session_rows(
            service, folders, user_id, running=running, app=request.app
        )
        return await json_response(rows)
    kept = shared_open_list(service, folders, user_id)
    if not (told and since and kept.is_behind(since)):
        await refreshed_open_list(service, folders, user_id, app=request.app)
    return await json_response(kept.since(since))
