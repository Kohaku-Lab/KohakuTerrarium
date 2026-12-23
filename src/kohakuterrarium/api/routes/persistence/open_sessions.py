"""Aggregate live and user-open saved conversations for the application rail."""

import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.first_list import tells_first_list
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.kept import kept_names
from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    conversation_coordination_key,
    detachable,
    resume_coordinator,
    session_coordination_key,
)
from kohakuterrarium.session.resume.staged import sent_name
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.projects import (
    annotate_rows,
    build_view,
    live_locations,
)
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.studio.persistence.session_index.entry import starter_name
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.live.tracking import kept_by
from kohakuterrarium.terrarium.multi_node.stopped_sessions import absent_sessions
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.file.look import file_key, is_dir, one_look
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


def _comes_back(session: Session, fact: dict[str, Any]) -> bool:
    """Whether a session is still being resumed; until then its saved row stands for it."""
    return not fact.get("path") and (
        fact.get("comes_back", False)
        or not any(creature.get("running") for creature in session.creatures)
    )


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
        fact = facts.get(listing.session_id) or {}
        own = not normalize_node(listing.node_id)
        if own and _comes_back(session, fact):
            continue
        meta: dict[str, Any] = {}
        saved_name: str | None = None
        if fact.get("path"):
            meta = fact["meta"]
            path = Path(fact["path"])
            key = fact.get("key") or file_key(path)
            live_paths.add(key)
            saved_name = normalize_session_stem(path)
        else:
            registry_meta = meta_registry.get(listing.session_id) or {}
            meta = dict(registry_meta)
            remote_path = str(meta.get("remote_session_path") or "")
            if remote_path:
                saved_name = normalize_session_stem(Path(sent_name(remote_path)))

        # A folded live cluster has one listing but several persisted member
        # files. Suppress every member mirror from the dormant half of the rail.
        for member_id in groups.get(listing.session_id, {listing.session_id}):
            member_meta = meta_registry.get(member_id) or {}
            member_path = str(member_meta.get("remote_session_path") or "")
            if member_path:
                live_paths.add(file_key(member_path))
            member_conversation_id = str(member_meta.get("conversation_id") or "")
            if member_conversation_id:
                live_conversation_ids.add(member_conversation_id)

        conversation_id = str(meta.get("conversation_id") or "") or None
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
    return rows, live_paths, live_conversation_ids


def _dormant_row(
    row: dict[str, Any], kept: dict[str, dict[str, str]]
) -> dict[str, Any]:
    agents = [str(agent) for agent in (row.get("agents") or [])]
    saved_name = str(row.get("name", "") or "")
    display_name = str(row.get("terrarium_name", "") or "")
    if not display_name:
        display_name = agents[0] if agents else saved_name
    conversation_id = str(row.get("conversation_id") or "")
    return {
        "id": conversation_id,
        "conversation_id": conversation_id,
        "runtime_id": None,
        "saved_name": saved_name,
        "title": str(row.get("title") or ""),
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
        "last_active": str(row.get("last_active", "") or ""),
        "pwd_change_pending": row.get("pwd_change_pending", False),
        "pwd_change_error": row.get("pwd_change_error"),
        "kept_by": kept.get(saved_name),
        "started_by": str(row.get("started_by") or ""),
    }


def _saved_conversation_paths(path: Path, session_dir: Path) -> list[Path]:
    """Resolve cluster members that share the selected saved conversation."""
    selected = SessionStore.open_readonly(path)
    try:
        conversation_id = str(selected.meta.get("conversation_id") or "")
        raw_members = selected.meta.get("cluster_members")
    finally:
        selected.close(update_status=False)

    paths = [path]
    if isinstance(raw_members, list):
        for member in raw_members:
            sid = member.get("sid") if isinstance(member, dict) else None
            if not isinstance(sid, str) or not sid:
                continue
            candidate = resolve_session_path_in(
                str(member.get("file") or sid), session_dir=session_dir
            )
            if candidate is None:
                continue
            candidate_store = SessionStore.open_readonly(candidate)
            try:
                candidate_id = str(candidate_store.meta.get("conversation_id") or "")
            finally:
                candidate_store.close(update_status=False)
            if conversation_id and candidate_id == conversation_id:
                paths.append(candidate)

    unique: dict[str, Path] = {}
    for candidate in paths:
        unique.setdefault(file_key(candidate), candidate)
    return list(unique.values())


def _end_saved_conversation(path: Path, session_dir: Path) -> None:
    """End every host-side member copy, rolling back partial marker writes."""
    updated: list[tuple[Path, bool, str]] = []
    try:
        for member_path in _saved_conversation_paths(path, session_dir):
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


def build_open_session_rows(
    service: TerrariumService, session_dir: Path, facts: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Active rows plus saved rows explicitly marked as open.

    ``facts`` is what :func:`live_facts` tells of the running sessions; their
    files are not opened.
    """
    with one_look():
        return _open_rows(service, Path(session_dir), facts)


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

    index = get_session_index_default(session_dir)
    reconcile_guarded(session_dir, index, full_rescan=False, running=live_paths)
    folder = file_key(session_dir)
    dormant_rows: list[dict[str, Any]] = []
    kept = kept_names(session_dir, but=live_paths)
    for indexed in index.iter_entries():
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
        filename = os.path.normcase(str(indexed.get("filename") or ""))
        if live_paths & {
            os.path.join(folder, filename),
            os.path.join(folder, "mirror", filename),
        }:
            continue
        row = _dormant_row(indexed, kept)
        if row["id"] in used_ids:
            continue
        used_ids.add(str(row["id"]))
        dormant_rows.append(row)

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
    """End a live or dormant conversation without implicitly resuming it."""
    rows = await asyncio.to_thread(
        build_open_session_rows, service, session_dir, await live_facts(service)
    )
    row = next(
        (
            item
            for item in rows
            if (item.get("conversation_id") or item.get("id")) == conversation_id
        ),
        None,
    )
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

    async def _end() -> dict[str, Any]:
        # A session of a machine that is away is saved under the id it runs by there.
        runtime_id = row.get("runtime_id") or next(
            iter(absent_sessions(service, {saved_name})), None
        )
        ended = {"status": "ended", "conversation_id": conversation_id, "waiting": []}
        if runtime_id:
            waiting = await lifecycle.end_session(service, str(runtime_id))
            return {**ended, "waiting": waiting}

        path = resolve_session_path_in(saved_name, session_dir=session_dir)
        if path is None:
            raise HTTPException(status_code=404, detail="saved conversation not found")
        await asyncio.to_thread(_end_saved_conversation, path, session_dir)
        index = get_session_index_default(session_dir=session_dir)
        await run_in_persistence_executor(
            reconcile_guarded, session_dir, index, full_rescan=False
        )
        return ended

    try:
        return await resume_coordinator.run(
            coordination_key,
            _end,
            intent=f"end:{conversation_id}",
        )
    except RuntimeError as exc:
        if "conflicting resume request" in str(exc):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise


def build_open_rows_with_projects(
    service: TerrariumService,
    session_dir: Path,
    facts: dict[str, dict[str, Any]],
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    """Open rows, each with ``project`` (``{"id", "name"}`` or ``None``)."""
    with one_look():
        rows = build_open_session_rows(service, session_dir, facts)
        view = build_view(
            get_session_index_default(session_dir),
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
    for creature in creatures:
        turn = creature.turn
        by_graph.setdefault(creature.graph_id, []).append(
            {**turn, "creature": creature.name} if turn is not None else None
        )
    return by_graph


async def _attach_turns(service: TerrariumService, rows: list[dict]) -> None:
    """Add each live row's ``turn``, the creatures ``waiting`` for a person and
    what they ask (``asks``)."""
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
            locations[row["runtime_id"]] = row["node_id"]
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
        if row["turn"] is not None:
            row["turn"].pop("ask", None)


async def open_session_rows(
    service: TerrariumService, session_dir: Path, user_id: int | None
) -> list[dict]:
    """The user's conversations that are live or not ended, with their running turns."""
    rows = await run_in_persistence_executor(
        build_open_rows_with_projects,
        service,
        session_dir,
        await live_facts(service),
        user_id,
    )
    try:
        await _attach_turns(service, rows)
    except Exception:
        logger.warning("Failed to attach open session turns", exc_info=True)
        for row in rows:
            if row["is_live"]:
                row["turn"], row["waiting"], row["asks"] = None, [], []
    return rows


@router.get("/open", dependencies=[Depends(tells_first_list)])
async def list_open_sessions(
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Return conversations that are live or not explicitly ended by the user."""
    user_id = user.id if user is not None else None
    return await open_session_rows(service, session_dir, user_id)
