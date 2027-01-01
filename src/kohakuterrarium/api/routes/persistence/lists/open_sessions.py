"""Aggregate live and user-open saved conversations for the application rail."""

import asyncio
import os
from collections.abc import Collection, Iterable
from contextlib import suppress
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.answers.json_response import json_response
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.lists.coming_rows import say_coming
from kohakuterrarium.api.routes.persistence.lists.kept import (
    call_by_creature,
    call_starters,
    kept_names,
)
from kohakuterrarium.api.routes.persistence.lists.of_away import (
    say_what_is_asked_away,
)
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
from kohakuterrarium.api.routes.persistence.lists.without_process import (
    say_what_files_say,
)
from kohakuterrarium.api.routes.persistence.lists.worker_rows import judge_worker_rows
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.hypha.place import Place, files_node, parse_place
from kohakuterrarium.session.files import lasting_path, session_key
from kohakuterrarium.session.named import named_by_user
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.staged import sent_name
from kohakuterrarium.studio.node.sessions.letting_go import let_go
from kohakuterrarium.studio.persistence.ended import end_saved
from kohakuterrarium.studio.persistence.given_names import show_given
from kohakuterrarium.studio.persistence.listed.waiting import (
    is_open,
    left_in_files,
    noted_in,
    of_turns,
    to_decide,
)
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_end
from kohakuterrarium.studio.persistence.projects import (
    annotate_rows,
    annotate_teams,
    build_view,
    live_locations,
)
from kohakuterrarium.studio.persistence.projects.paths import normalize_node
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
    open_session_index,
)
from kohakuterrarium.studio.persistence.session_index.entry import starter_name
from kohakuterrarium.studio.persistence.session_index.exchange import saved_summary
from kohakuterrarium.studio.persistence.session_index.folding import (
    PARTS,
    called,
    is_old_row,
    place_of_row,
)
from kohakuterrarium.studio.persistence.session_index.late_talk import look
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import (
    normalize_session_stem,
    resolve_session_path,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.cluster.fold import (
    absent_members,
    cluster_groups,
    home_member,
)
from kohakuterrarium.studio.sessions.live.tracking import STUDIO, kept_by
from kohakuterrarium.terrarium.multi_node.channels.reading import cluster_members_for
from kohakuterrarium.terrarium.multi_node.clocks import clock_ahead, times_here
from kohakuterrarium.terrarium.multi_node.late import SOON_SECONDS
from kohakuterrarium.terrarium.multi_node.soon import known_last, list_soon
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.terrarium.session.joined_name import title_in_meta
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.utils.file.look import file_key, is_dir, one_look
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.found_at import found_at

logger = get_logger(__name__)
router = Router()


def _call(
    rows: list[dict[str, Any]], parts: dict[str, set[str]], indexed: dict[str, dict]
) -> None:
    """Name the running sessions by what all of their parts are saved as, and by what is
    known already and their files may not have yet."""
    for row in rows:
        here, saved_parts = {"node_id": "", **row.pop("own")}, []
        for name in sorted(parts[row["runtime_id"]]):
            if (part := indexed.get(name)) is None:
                continue
            if normalize_node(part.get("node_id")):
                saved_parts.append(part)
            else:
                here = {**part, **here}
        row |= called([here, *saved_parts])


def _by_name(index: SessionIndex) -> dict[str, dict]:
    """The saved rows by the names their sessions are opened by."""
    return {str(one.get("name") or ""): one for one in index.stored()}


def _seen_as_saved(rows: list[dict[str, Any]], indexed: dict[str, dict]) -> None:
    """Tell of the sessions on other machines what only their saved rows say."""
    for row in rows:
        away = normalize_node(row["node_id"])
        name = row.get("saved_name") or (row["runtime_id"] if away else "")
        saved = indexed.get(str(name))
        if not saved:
            continue
        if away:
            row["last_active"] = max(
                row["last_active"], str(saved.get("last_active") or "")
            )
            row["pwd"] = str(saved.get("pwd") or row["pwd"])
            for moving in ("pwd_change_pending", "pwd_change_error"):
                row[moving] = saved.get(moving) or row[moving]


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
        elif record_of(service).worker_of(listing.session_id):
            # Away since before this host started: only its copy here tells of it.
            copy = service.mirror.path_of(listing.session_id)
            if copy.exists():
                saved_name = normalize_session_stem(copy)
                with suppress(Exception):  # a damaged copy never hides the others
                    lead_meta = read_session_meta(copy, keys=("conversation_id",))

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
        # The file of one on another machine may not have a name given just now.
        told = {"title": str(meta["name"])} if named_by_user(meta) else {}
        if fact.get("path") and not fact.get("unread"):
            about = saved_summary(meta)
            told = {
                "title": (title := title_in_meta(meta)),
                "kt_name": "" if title else str(meta.get("name") or ""),
                "summary": about["text"],
                "summary_source": about["source"],
                "created_at": str(meta.get("created_at") or ""),
            }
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
        place = _place_of(next(iter(session.creatures), {}))
        if place:
            pwd = place.named_folder
        rows.append(
            {
                "id": row_id,
                "conversation_id": conversation_id,
                "runtime_id": listing.session_id,
                "saved_name": saved_name,
                # What is known without its file, for ``_call``.
                "own": told,
                "config_name": session.name,
                "type": "terrarium" if is_terrarium else "creature",
                "status": "running",
                "is_live": True,
                "pwd": pwd,
                "place": place.base if place else "",
                "pwd_exists": ((not pwd or is_dir(pwd)) if own and not place else None),
                "pwd_change_pending": bool(movement and movement["pending"]),
                "pwd_change_error": movement["error"] if movement else None,
                "node_id": listing.node_id,
                "parts_away": _parts_away(service, listing.session_id),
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


def _parts_away(service: TerrariumService, session_id: str) -> list[str]:
    """The machines that are away with a part of a running team."""
    record = record_of(service)
    if not (away := set(record.away.values())):
        return []
    team = record.team_of(service, session_id)
    return sorted({node for node, graph in away if graph in team})


def _names_of_parts(service: TerrariumService, session_id: str) -> set[str]:
    """What the parts of a running team are saved as here, those of absent machines too."""
    team = cluster_groups(service).get(session_id, {session_id})
    mirror = getattr(service, "mirror", None)
    if mirror is None:
        return team
    return team | {normalize_session_stem(mirror.path_of(one)) for one in team}


def _as_late_as_its_parts(
    rows: list[dict[str, Any]], parts: dict[str, set[str]], saved: dict[str, dict]
) -> None:
    """A running team was last active when any part of it was, on every machine."""
    for row in rows:
        known = [saved.get(name, {}) for name in parts[row["runtime_id"]]]
        times = [str(one.get("last_active") or "") for one in known]
        row["last_active"] = max([row["last_active"], *times])


def _dormant_row(
    row: dict[str, Any], kept: dict[str, dict[str, str]]
) -> dict[str, Any]:
    agents = [str(agent) for agent in (row.get("agents") or [])]
    saved_name = str(row.get("name", "") or "")
    present = [{"name": name} for name in row.get("creatures") or ()]
    given = {**row, "name": row.get("kt_name")}
    display_name = name_in_meta(given, saved_name, creatures=present)
    conversation_id = str(row.get("conversation_id") or "")
    return {
        "id": conversation_id,
        "conversation_id": conversation_id,
        "runtime_id": None,
        "saved_name": saved_name,
        **called([row]),
        "config_name": display_name,
        "type": ("terrarium" if row.get("config_type") == "terrarium" else "creature"),
        "status": str(row.get("status", "") or "paused"),
        "is_live": False,
        "converts": is_old_row(row),
        "pwd": str(row.get("pwd", "") or ""),
        "pwd_exists": (
            None
            if normalize_node(row.get("node_id")) or row.get("place")
            else not row.get("pwd") or is_dir(row["pwd"])
        ),
        "node_id": str(row.get("node_id", "") or "_host"),
        "place": str(row.get("place") or ""),
        "creatures": [{"name": agent} for agent in agents],
        "parts": row.get("parts") or [],
        "last_active": str(row.get("last_active", "") or ""),
        "pwd_change_pending": row.get("pwd_change_pending", False),
        "pwd_change_error": row.get("pwd_change_error"),
        "kept_by": kept.get(saved_name) or _of_studio(row),
        "started_by": str(row.get("started_by") or ""),
        "questions": row.get("questions") or [],
        "stop_reason": row.get("stop_reason"),
        "stopped_drives": row.get("stopped_drives") or [],
        "cut_off": row.get("cut_off") or [],
    }


def _of_studio(row: dict[str, Any]) -> dict[str, str] | None:
    """Studio as the keeper of a session it began and goes on with no more."""
    made = row.get("studio")
    return {"kind": STUDIO, "id": made["folder"]} if made else None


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
        _seen_as_saved(rows, _by_name(_look_again(Path(session_dir), paths)))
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
    parts = {
        row["runtime_id"]: {
            *_names_of_parts(service, row["runtime_id"]),
            str(row.get("saved_name") or row["runtime_id"]),
        }
        for row in live_rows
    }
    live_saved_names: set[str] = set().union(*parts.values())
    for row in live_rows:
        saved_name = str(row.get("saved_name") or "")
        if saved_name:
            live_saved_names.add(saved_name)

    index = _look_again(session_dir, live_paths)
    folder = file_key(session_dir)
    waiting: list[dict[str, Any]] = []
    kept = kept_names(session_dir, but=live_paths)
    entries = index.stored()
    saved = _by_name(index)
    _call(live_rows, parts, saved)
    _seen_as_saved(live_rows, saved)
    _as_late_as_its_parts(live_rows, parts, saved)
    for indexed in entries:
        if not is_open(indexed):
            continue
        saved_name = str(indexed["name"])
        conversation_id = str(indexed["conversation_id"])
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
    dormant_rows: list[dict[str, Any]] = []
    for indexed in index.as_one(waiting):
        row = _dormant_row(indexed, kept)
        if row["id"] in used_ids:
            continue
        used_ids.add(str(row["id"]))
        dormant_rows.append(row)

    show_given(dormant_rows, "saved_name")
    rows = live_rows + dormant_rows
    call_starters(rows, session_dir)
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
        await asyncio.to_thread(
            end_saved,
            path,
            lambda name: resolve_session_path(name, session_dir, partial=False),
        )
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
    look(session_dir, index, running=running)
    return index


def _places_of(service: TerrariumService, row: dict[str, Any]) -> list[tuple[str, str]]:
    """Raw ``(node, pwd)`` of every part of a session, on every machine."""
    if not row["is_live"]:
        return [place_of_row(one) for one in row["parts"]]
    members = [*row["creatures"], *absent_members(service, row["runtime_id"])]
    return [_folder_of(one) for one in members]


def _place_of(creature: dict[str, Any]) -> Place | None:
    """The other place at which the tools of a creature work, if any."""
    at = creature.get("works_at")
    return parse_place(at["text"]) if at else None


def _folder_of(creature: dict[str, Any]) -> tuple[str, str]:
    """``(node, folder)`` of a creature, as files are asked for there."""
    if place := _place_of(creature):
        return files_node(creature.get("home_node"), place.base), place.named_folder
    return str(creature.get("home_node") or ""), str(creature.get("pwd") or "")


def build_open_rows_with_projects(
    service: TerrariumService,
    folders: SessionFolders,
    facts: dict[str, dict[str, Any]],
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    """Open rows, each with ``project`` (``{"id", "name"}`` or ``None``) and ``also_in``."""
    with one_look():
        rows = build_open_session_rows(service, folders.own, facts)
        call_by_creature(folders.own, rows)
        view = build_view(
            folders.index(),
            user_id=user_id,
            live=live_locations(rows),
            strict=False,
        )
        annotate_rows(view, rows)
        annotate_teams(view, [(row, _places_of(service, row)) for row in rows])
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
        _seen_as_saved(rows, _by_name(open_session_index(folders.own)))
        rows.sort(key=lambda row: str(row.get("last_active", "")), reverse=True)
        call_by_creature(folders.own, rows)
        view = build_view(
            folders.index(ready=False),
            user_id=user_id,
            live=live_locations(rows),
            strict=False,
        )
        annotate_rows(view, rows)
        annotate_teams(view, [(row, _places_of(service, row)) for row in rows])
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


def _turns_of(
    service: TerrariumService, creatures: Iterable[CreatureInfo], node: str = ""
) -> dict[str, list]:
    """By graph the turns of these creatures, which run on ``node``."""
    by_graph: dict[str, list] = {}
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


async def _turns_here(service: TerrariumService) -> dict[str, list]:
    """The turns of a service without other machines; none when it is busy."""
    try:
        creatures = await asyncio.wait_for(service.list_creatures(), SOON_SECONDS)
    except Exception:
        found_at()
        return {}
    return _turns_of(service, creatures)


async def _turns_on(
    service: TerrariumService, nodes: Collection[str]
) -> dict[str, dict[str, list] | None]:
    """The turns on each machine, on one that is late as known last; None on one that
    does not answer."""
    await list_soon(service, nodes=nodes)
    known, silent = record_of(service).creatures, service.unanswered_nodes()
    return {
        node: (
            None
            if node in silent or node not in known
            else _turns_of(service, known[node], node)
        )
        for node in nodes
    }


async def _attach_turns(service: TerrariumService, rows: list[dict]) -> dict[str, str]:
    """Add each live row's ``turn``, the creatures ``waiting`` for a person, what
    they ask (``asks``), all open ``questions`` of the tool ``ask``, the
    ``stopped_drives`` that need the user, what a restart ``cut_off`` and when a person
    last asked one of the creatures for something (``asked_at``); ``last_known`` are its
    machines that say nothing now. Returns the graphs of other machines that did not
    answer, each with its machine."""
    live = [row for row in rows if row["is_live"]]
    silent: dict[str, str] = {}
    if not live:
        return silent
    if callable(getattr(service, "service_for", None)):
        members = [
            cluster_members_for(service, row["runtime_id"])
            or [(row["node_id"], row["runtime_id"])]
            for row in live
        ]
        nodes = {node for group in members for node, _graph in group}
        snapshots = await _turns_on(service, nodes)
        old = known_last(service)
        for row, group in zip(live, members):
            names = {normalize_node(node) for node, _graph in group} & old
            row["last_known"] = sorted(names)
        by_row = [
            [
                turn
                for node, graph in group
                for turn in (snapshots[node] or {}).get(graph, [None])
            ]
            for group in members
        ]
        silent = {
            graph: normalize_node(node)
            for group in members
            for node, graph in group
            if snapshots[node] is None and normalize_node(node)
        }
    else:
        snapshot = await _turns_here(service)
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
        row["cut_off"] = of_turns(turns)
        asked = [turn["asked_at"] for turn in turns if turn and turn.get("asked_at")]
        row["asked_at"] = max(asked, default=None)
        if row["turn"] is not None:
            for key in ("ask", "questions", "stopped_drives", "restart", "asked_at"):
                row["turn"].pop(key, None)
    return silent


async def _say_what_waits(
    app: Any, service: TerrariumService, folders: SessionFolders, rows: list[dict]
) -> None:
    """Judge the ``stop_reason`` of the rows that do not run as the saved list does.

    One that did not come back gets ``return_failed`` too, one whose machine is away
    ``is_away``.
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
        row["of_port"] = found.get("of_port")
        row["former_ends"] = found.get("former_ends", False)
        node = normalize_node(row["node_id"])
        row["is_away"] = bool(node) and node not in listed
        if row["is_away"]:
            # Its questions come from the copy of its session; no Drive is decided there now.
            row["questions"], row["stopped_drives"] = [], []
    away = [row["id"] for row in waiting if row["is_away"]]
    await run_in_persistence_executor(partial(left_in_files, waiting, away=away))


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
    rows = await run_in_persistence_executor(
        build_running_rows if running else build_open_rows_with_projects,
        service,
        folders,
        await live_facts(service),
        user_id,
    )
    await _say_what_waits(app, service, folders, rows)
    silent: dict[str, str] = {}
    try:
        silent = await _attach_turns(service, rows)
    except Exception:
        logger.warning("Failed to attach open session turns", exc_info=True)
        found_at()
        for row in rows:
            if row["is_live"]:
                row["turn"], row["waiting"], row["asks"] = None, [], []
                row["questions"], row["stopped_drives"] = [], []
                row["cut_off"], row["asked_at"] = [], None
    await run_in_persistence_executor(say_what_files_say, service, folders.own, rows)
    await say_what_is_asked_away(service, rows, silent)
    for row in rows:
        row["to_decide"] = to_decide(row)
    return rows


async def saved_open_rows(
    service: TerrariumService, folders: SessionFolders, user_id: int | None
) -> list[dict]:
    """The user's conversations that are not ended, all as their files say.

    For a node that is asleep: this does not wake it.
    """
    rows = await run_in_persistence_executor(
        build_open_rows_with_projects, service, folders, {}, user_id
    )
    for row in rows:
        row["cut_off"] = noted_in(row)
    return rows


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
