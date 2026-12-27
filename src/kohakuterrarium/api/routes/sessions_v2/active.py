"""Expose lifecycle operations for engine-backed sessions.

A session represents one engine graph regardless of creature count or whether it
originated from a creature config or a recipe. Legacy agent and terrarium routes
adapt the same session model for older clients.
"""

import asyncio
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml
from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.session_folders import get_session_owner
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.api.places.routes import chosen_place
from kohakuterrarium.api.routes.gems.looks import get_looks
from kohakuterrarium.api.routes.persistence.lists.coming_rows import is_restoring
from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    conversation_coordination_key,
    detachable,
    resume_coordinator,
)
from kohakuterrarium.api.routes.persistence.resume.managers import open_saved
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routes.sessions_v2.start_there import Bringer
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import (
    AgentCreate,
    CreatureAdd,
    LookRequest,
    RecipeApply,
    RenameRequest,
    SpawnBudget,
    TerrariumCreate,
)
from kohakuterrarium.api.start_errors import start_errors_told
from kohakuterrarium.errors import NotFoundError, error_text
from kohakuterrarium.looks.made import MadeLooks
from kohakuterrarium.studio.node.sessions.here import (
    ask_here,
    ask_what_runs_here,
    runs_here,
)
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, ask_live
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.cluster.fold import home_member
from kohakuterrarium.studio.sessions.creature import budding
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.left_out import use_all_parts
from kohakuterrarium.studio.sessions.owner import record_owner
from kohakuterrarium.studio.sessions.registry import session_pwd
from kohakuterrarium.studio.sessions.rejoined import follow_sessions
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import machines_of
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.multi_node.soon import known_last
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = Router()

# Workers that did not answer the list: percent-encoded names, comma-separated.
UNANSWERED_NODES_HEADER = "X-KT-Unanswered-Nodes"

# How long a request waits for a session that comes back after a restart.
COMING_SECONDS = 20.0


class CreaturePayload(BaseModel):
    """Describe a single-creature session to start."""

    config_path: str
    llm: str | None = None
    pwd: str | None = None
    name: str | None = None
    name_suggested: bool = False
    on_node: str | None = None  # Omission targets the lab host.
    works_at: str | None = None  # Another place for the tools; see hypha/place.py.
    package_tools_here: bool | None = None  # Tools of packages go on here all the same.
    watched: bool = False  # A person sees the session and can be asked.


async def _runtime_conversation_id(service: TerrariumService, session_id: str) -> str:
    """Return the stable conversation identity, falling back to the runtime ID."""
    conversation_id = ""
    with suppress(SessionNotLiveError):
        conversation_id = await ask_live(
            service, "sessions.conversation_id", session_id
        )
    meta = lifecycle.meta_for(service).get(session_id) or {}
    return conversation_id or str(meta.get("conversation_id") or session_id)


async def _run_lifecycle_action(
    service: TerrariumService,
    session_id: str,
    session_dir: Path,
    *,
    verb: str,
) -> list[dict[str, str]]:
    """Serialize active stop/end with saved-session resume and rail end.

    Returns the parts of the session that stop once their machine is back.
    """
    conversation_id = await _runtime_conversation_id(service, session_id)
    key = conversation_coordination_key(conversation_id, session_dir)
    end = lifecycle.end_session if verb == "end" else lifecycle.stop_session

    try:
        return await resume_coordinator.run(
            key,
            lambda: end(service, session_id),
            intent=f"{verb}:{conversation_id}",
            ends=True,
        )
    except RuntimeError as exc:
        if "conflicting resume request" in str(exc):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise


async def _put_practice_away(service: TerrariumService) -> dict[str, str]:
    """End a practice session that is over, now that there is a real one: ``put_away``, its id."""
    if not runs_here(service):
        return {}
    try:
        ended = await ask_here(service, "tutorial.put_away")
    except Exception as error:  # noqa: BLE001 - the session that was asked for runs
        logger.warning("The practice session was not ended", error=str(error))
        ended = ""
    return {"put_away": ended} if ended else {}


@router.post("/creature")
@detachable
async def create_creature_session(
    req: CreaturePayload,
    service: TerrariumService = Depends(get_service),
    owner: str = Depends(get_session_owner),
    work: WorkFolders = Depends(get_work_folders),
    bringer: Bringer = Depends(),
    paths: HostPaths = Depends(get_host_paths),
):
    """Start a single-creature session on the host or a selected worker.

    Standalone services ignore the worker target.
    """
    node = req.on_node or HOST_NODE
    pwd = await work.start_in(req.pwd, service=service, node=node)
    works_at = await chosen_place(req.works_at, paths)
    config = await bringer.creature(req.config_path, node)
    with start_errors_told():
        session = await lifecycle.start_creature(
            service,
            config_path=config.config,
            sent=config.folder,
            llm=req.llm,
            pwd=pwd,
            name=req.name,
            name_suggested=req.name_suggested,
            on_node=node,
            watched=req.watched,
            works_at=works_at,
            package_tools_here=req.package_tools_here,
        )
        await record_owner(service, session, owner)
        if config.folder:
            await bringer.dress(session, req.config_path, node)
        away = await _put_practice_away(service)
        return {**session.to_dict(), "status": "running", **away}


@router.post("/terrarium")
@detachable
async def create_terrarium_session(
    req: TerrariumCreate,
    service: TerrariumService = Depends(get_service),
    owner: str = Depends(get_session_owner),
    work: WorkFolders = Depends(get_work_folders),
    bringer: Bringer = Depends(),
    paths: HostPaths = Depends(get_host_paths),
):
    """Start the complete recipe on the explicitly selected runtime node."""
    node = req.on_node or HOST_NODE
    pwd = await work.start_in(req.pwd, service=service, node=node)
    works_at = await chosen_place(req.works_at, paths)
    await bringer.team(req.config_path, node)
    with start_errors_told():
        session = await lifecycle.start_terrarium(
            service,
            config_path=req.config_path,
            pwd=pwd,
            name=req.name,
            name_suggested=req.name_suggested,
            llm=req.llm,
            on_node=node,
            watched=req.watched,
            works_at=works_at,
            package_tools_here=req.package_tools_here,
        )
        await record_owner(service, session, owner)
        await bringer.dress(session, req.config_path, node)
        away = await _put_practice_away(service)
        return {**session.to_dict(), "status": "running", **away}


# Compatibility routes preserve historical response identifiers while using the
# unified session model.


@router.post("/agents")
@detachable
async def create_agent_compat(
    req: AgentCreate,
    service: TerrariumService = Depends(get_service),
    owner: str = Depends(get_session_owner),
    work: WorkFolders = Depends(get_work_folders),
    bringer: Bringer = Depends(),
    paths: HostPaths = Depends(get_host_paths),
):
    node = req.on_node or HOST_NODE
    pwd = await work.start_in(req.pwd, service=service, node=node)
    works_at = await chosen_place(req.works_at, paths)
    config = await bringer.creature(req.config_path, node)
    with start_errors_told():
        session = await lifecycle.start_creature(
            service,
            config_path=config.config,
            sent=config.folder,
            llm=req.llm,
            pwd=pwd,
            name=req.name,
            name_suggested=req.name_suggested,
            on_node=node,
            watched=req.watched,
            works_at=works_at,
            package_tools_here=req.package_tools_here,
        )
        await record_owner(service, session, owner)
        if config.folder:
            await bringer.dress(session, req.config_path, node)
        creature_id = (
            session.creatures[0].get("creature_id") if session.creatures else ""
        )
        return {
            "agent_id": creature_id,
            "session_id": session.session_id,
            "status": "running",
            **await _put_practice_away(service),
        }


@router.post("/terrariums")
@detachable
async def create_terrarium_compat(
    req: TerrariumCreate,
    service: TerrariumService = Depends(get_service),
    owner: str = Depends(get_session_owner),
    work: WorkFolders = Depends(get_work_folders),
    bringer: Bringer = Depends(),
    paths: HostPaths = Depends(get_host_paths),
):
    node = req.on_node or HOST_NODE
    pwd = await work.start_in(req.pwd, service=service, node=node)
    works_at = await chosen_place(req.works_at, paths)
    await bringer.team(req.config_path, node)
    with start_errors_told():
        session = await lifecycle.start_terrarium(
            service,
            config_path=req.config_path,
            pwd=pwd,
            name=req.name,
            name_suggested=req.name_suggested,
            llm=req.llm,
            on_node=node,
            watched=req.watched,
            works_at=works_at,
            package_tools_here=req.package_tools_here,
        )
        await record_owner(service, session, owner)
        await bringer.dress(session, req.config_path, node)
        away = await _put_practice_away(service)
        return {"terrarium_id": session.session_id, "status": "running", **away}


@router.post("/agents/{creature_id}/rename")
async def rename_agent(
    creature_id: str,
    req: RenameRequest,
    service: TerrariumService = Depends(get_service),
):
    try:
        return await lifecycle.rename_creature(service, creature_id, req.name)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/terrariums/{session_id}/rename")
async def rename_terrarium(
    session_id: str,
    req: RenameRequest,
    service: TerrariumService = Depends(get_service),
):
    try:
        sess = await lifecycle.rename_session(service, session_id, req.name)
        return {"session_id": sess.session_id, "name": sess.name}
    except KeyError:
        raise HTTPException(404, f"session {session_id!r} not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/{session_id}/creatures/{creature_id}/rename")
async def rename_session_creature(
    session_id: str,
    creature_id: str,
    req: RenameRequest,
    service: TerrariumService = Depends(get_service),
):
    try:
        return await lifecycle.rename_creature(service, creature_id, req.name)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/{session_id}/creatures/{creature_id}/look")
async def set_creature_look(
    session_id: str,
    creature_id: str,
    req: LookRequest,
    service: TerrariumService = Depends(get_service),
    looks: MadeLooks = Depends(get_looks),
):
    """Show a creature with another picture: the id of a look of KT or of the account."""
    await asyncio.to_thread(looks.check, req.look)
    try:
        return await lifecycle.set_look(service, creature_id, req.look)
    except KeyError:
        raise HTTPException(404, f"creature {creature_id!r} not found")


async def _resolve_session(service: TerrariumService, identifier: str):
    """Resolve a live session from a graph or creature identifier.

    A session that a merge ended leads to the one it is part of now.

    Creature lookup is service-routed for worker-hosted sessions. Async session
    reads refresh cached remote model metadata before returning, preserving
    bookmarked creature URLs as graphs grow.
    """
    try:
        return await lifecycle.get_session_async(service, identifier)
    except KeyError:
        gid = await lifecycle.find_session_for_creature(service, identifier)
        gid = gid or lifecycle.successor_of(service, identifier)
        if gid is not None:
            return await lifecycle.get_session_async(service, gid)
        raise


@router.delete("/agents/{creature_id}")
@detachable
async def stop_creature_by_id(
    creature_id: str,
    service: TerrariumService = Depends(get_service),
    session_dir: Path = Depends(resolve_request_session_dir),
):
    sid = await lifecycle.find_session_for_creature(service, creature_id)
    if sid is None:
        raise HTTPException(404, f"Agent not found: {creature_id}")
    try:
        waiting = await _run_lifecycle_action(
            service,
            sid,
            session_dir,
            verb="stop",
        )
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    return {"status": "stopped", "waiting": waiting}


@router.delete("/terrariums/{session_id}")
@detachable
async def stop_terrarium_session(
    session_id: str,
    service: TerrariumService = Depends(get_service),
    session_dir: Path = Depends(resolve_request_session_dir),
):
    try:
        waiting = await _run_lifecycle_action(
            service,
            session_id,
            session_dir,
            verb="stop",
        )
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    return {"status": "stopped", "waiting": waiting}


@router.get("/agents")
async def list_active_agents(service: TerrariumService = Depends(get_service)):
    """Return single-creature sessions in the legacy agent shape.

    Refresh remote metadata first so worker-side model switches appear in the
    listing. Sessions leave this view after gaining additional creatures.
    """
    await follow_sessions(service)
    return await asyncio.to_thread(_list_solo_legacy_sync, service)


@router.get("/terrariums")
async def list_active_terrariums(service: TerrariumService = Depends(get_service)):
    """Return multi-creature sessions in the legacy terrarium shape.

    Refresh remote metadata first so worker-side model switches appear in the
    listing.
    """
    await follow_sessions(service)
    return await asyncio.to_thread(_list_multi_legacy_sync, service)


@router.get("/agents/{creature_id}")
async def get_creature_status(
    creature_id: str, service: TerrariumService = Depends(get_service)
):
    """Return a graph or creature identifier in the legacy agent shape."""
    try:
        sess = await _resolve_session(service, creature_id)
    except KeyError:
        raise HTTPException(404, f"Agent not found: {creature_id}")
    return _session_legacy_agent_response(sess)


@router.get("/terrariums/{session_id}")
async def get_terrarium_session(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """Return a graph or creature identifier in the legacy terrarium shape."""
    try:
        sess = await _resolve_session(service, session_id)
    except KeyError:
        raise HTTPException(404, f"Terrarium not found: {session_id}")
    return _session_legacy_terrarium_response(sess)


async def active_session_rows(service: TerrariumService) -> list[dict]:
    """Every active session; those of a silent or late worker as last known.

    Refresh remote metadata first so model changes made directly on workers are
    visible on the next read. ``machines`` are those of a session with its team, and
    ``last_known`` the ones that are away (``parts_away``) or say nothing now.
    """
    await follow_sessions(service)
    listed = await lifecycle.listed_sessions(service)
    old, record = known_last(service), record_of(service)
    rows = []
    for one in listed:
        team = record.team_of(service, one.session_id)
        machines = {one.node_id, *machines_of(service, team).values()}
        away = machines & record.left.keys()
        told = {
            "machines": sorted(machines),
            "last_known": sorted(machines & old | away),
            "parts_away": sorted(away),
        }
        rows.append({**one.to_dict(), **told})
    return rows


async def active_session_row(service: TerrariumService, session_id: str) -> dict:
    """One session by graph or creature identifier; ``KeyError`` when there is none."""
    return (await _resolve_session(service, session_id)).to_dict()


@router.get("")
async def list_active_sessions(
    response: Response, service: TerrariumService = Depends(get_service)
):
    """Return every active session in the unified shape.

    Sessions of a worker that did not answer yet are listed as last known, and
    ``X-KT-Unanswered-Nodes`` names the worker.
    """
    rows = await active_session_rows(service)
    if silent := sorted(known_last(service)):
        response.headers[UNANSWERED_NODES_HEADER] = ",".join(map(quote, silent))
    return rows


@router.get("/{session_id}")
async def get_active_session(
    session_id: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
):
    """Return one unified session by graph or creature identifier.

    One that comes back is waited for, up to ``COMING_SECONDS``.
    """
    return (await _once_it_is_back(request, service, session_id)).to_dict()


async def _once_it_is_back(
    request: Request, service: TerrariumService, session_id: str
) -> Session:
    """A session with all of its creatures; 404 when there is none.

    One that is being resumed is waited for, and one that is not there yet while the
    sessions of the last run come back, both up to ``COMING_SECONDS``.
    """
    ends = asyncio.get_running_loop().time() + COMING_SECONDS
    asked = False
    while True:
        waits = asyncio.get_running_loop().time() < ends
        # Asked first: it may have come back between the two.
        restoring = is_restoring(request.app)
        try:
            session = await _resolve_session(service, session_id)
            if not waits or not lifecycle.is_coming(service, session.session_id):
                return session
        except KeyError as e:
            # One that begins just now is not in the last report.
            if not asked and (asked := await ask_what_runs_here(service)):
                continue
            if not waits or not restoring:
                raise HTTPException(404, error_text(e))
        await asyncio.sleep(0.1)


@router.get("/{session_id}/away")
async def get_away_session(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """A session whose machine is away, as it was known last; ``404`` for another."""
    try:
        return lifecycle.away_session(service, session_id).to_dict()
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.post("/{session_id}/end")
@detachable
async def end_active_session(
    session_id: str,
    service: TerrariumService = Depends(get_service),
    session_dir: Path = Depends(resolve_request_session_dir),
):
    """Explicitly end a conversation and remove its runtime."""
    try:
        waiting = await _run_lifecycle_action(
            service,
            session_id,
            session_dir,
            verb="end",
        )
        return {"status": "ended", "waiting": waiting}
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.delete("/{session_id}")
@detachable
async def stop_active_session(
    session_id: str,
    service: TerrariumService = Depends(get_service),
    session_dir: Path = Depends(resolve_request_session_dir),
):
    """Stop a session. ``waiting`` names its parts on machines that are away: they stop
    once their machine is back."""
    try:
        waiting = await _run_lifecycle_action(
            service,
            session_id,
            session_dir,
            verb="stop",
        )
        return {"status": "stopped", "waiting": waiting}
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.post("/{session_id}/use-all-parts")
@detachable
async def use_all_session_parts(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """Load a session from elsewhere again with all that its file names; it stays so."""
    try:
        return {"session_id": await use_all_parts(service, session_id, open_saved)}
    except KeyError as e:
        raise HTTPException(404, error_text(e))


@router.post("/{session_id}/keep")
async def keep_active_session(
    session_id: str, service: TerrariumService = Depends(get_service)
):
    """Take back that a session stops or ends once its machine is back."""
    return {"kept": lifecycle.keep_session(service, session_id)}


@router.get("/{session_id}/creatures")
async def list_session_creatures(
    session_id: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
):
    """The creatures of a session, those of its team on other machines included.

    A session that comes back is waited for, up to ``COMING_SECONDS``.
    """
    return (await _once_it_is_back(request, service, session_id)).creatures


@router.post("/{session_id}/creatures")
@detachable
async def add_session_creature(
    session_id: str,
    req: CreatureAdd,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
    work: WorkFolders = Depends(get_work_folders),
):
    # A path source becomes base_config so it resolves like a recipe entry;
    # an inline document is the creature's own config data.
    if req.config_path:
        data = {"name": req.name, "base_config": req.config_path}
    else:
        try:
            inline = yaml.safe_load(req.config_yaml)
        except yaml.YAMLError as e:
            raise HTTPException(400, f"config_yaml is not valid YAML: {e}")
        if not isinstance(inline, dict):
            raise HTTPException(400, "config_yaml must be a mapping")
        if "channels" in inline:
            raise HTTPException(
                400,
                "config_yaml: 'channels' is a recipe key; pass listen/send channels instead",
            )
        data = {**inline, "name": req.name}
    session_id = home_member(service, session_id)
    pwd = session_pwd(service, session_id)
    base = Path(pwd) if pwd else None
    if work.limited and req.config_path:
        node = (lifecycle.meta_for(service).get(session_id) or {}).get("on_node")
        await work.check_config(
            req.config_path, service=service, node=node or HOST_NODE, base=pwd
        )
    else:
        await asyncio.to_thread(paths.check_values, data, base=base)
    cfg = CreatureConfig(
        name=req.name,
        config_data=data,
        base_dir=base or Path.cwd(),
        listen_channels=req.listen_channels,
        send_channels=req.send_channels,
    )
    try:
        with start_errors_told():
            cid = await _added(
                service,
                session_id,
                cfg,
                llm=req.llm,
                watched=req.watched,
                works_at=await chosen_place(req.works_at, paths),
                package_tools_here=req.package_tools_here,
            )
    except NotFoundError as e:
        raise HTTPException(404, str(e))
    return {"creature_id": cid, "status": "running"}


async def _added(
    service: TerrariumService,
    session_id: str,
    config: CreatureConfig,
    **how: Any,
) -> str:
    """The id of a creature that joined; a mistyped field in its config is a 400."""
    try:
        return await lifecycle.add_creature(service, session_id, config, **how)
    except (TypeError, AttributeError) as e:
        raise HTTPException(400, error_text(e)) from e


@router.post("/{session_id}/recipes")
@detachable
async def apply_session_recipe(
    session_id: str,
    req: RecipeApply,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
    work: WorkFolders = Depends(get_work_folders),
):
    session_id = home_member(service, session_id)
    pwd = session_pwd(service, session_id)
    if work.limited:
        await work.check_config(req.config_path, base=pwd)
    else:
        named = {"config_path": req.config_path}
        base = Path(pwd) if pwd else None
        await asyncio.to_thread(paths.check_values, named, base=base)
    try:
        with start_errors_told():
            created = await lifecycle.apply_recipe_to_session(
                service, session_id, config_path=req.config_path, watched=req.watched
            )
    except NotFoundError as e:
        raise HTTPException(404, str(e))
    return {"creature_ids": created}


@router.delete("/{session_id}/creatures/{creature_id}")
@detachable
async def remove_session_creature(
    session_id: str,
    creature_id: str,
    subtree: bool = False,
    service: TerrariumService = Depends(get_service),
):
    """Remove a creature, with ``subtree`` also everything spawned below it.

    ``waiting`` names those on a machine that is away: they go when it is back.
    ``copies`` has the ``name``, ``folder`` and ``branch`` of each copy of a project that
    stays, because a bud changed something in it that is nowhere else.
    """
    cid = await resolve_creature_id(
        service, creature_id, session_id, by_id=True, or_absent=True
    )
    info = await service.get_creature_info(cid)
    if info is not None and info.guest is not None:
        await asyncio.to_thread(LinkKeys().forget, cid)
    going = await budding.going_with(service, cid, subtree=subtree)
    try:
        waiting = await lifecycle.remove_creature(
            service, session_id, cid, subtree=subtree
        )
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    if waiting is None:
        raise HTTPException(404, f"creature {creature_id!r} not found in session")
    copies = await budding.copies_left(service, going)
    return {"status": "removed", "waiting": waiting, "copies": copies}


@router.put("/{session_id}/creatures/{creature_id}/spawn")
async def set_creature_spawn_budget(
    session_id: str,
    creature_id: str,
    req: SpawnBudget,
    service: TerrariumService = Depends(get_service),
):
    """Change how many creatures may live below a creature or in its line."""
    limits = req.model_dump(exclude_none=True)
    if not limits:
        raise HTTPException(400, "give limit, first or ratio")
    cid = await resolve_creature_id(service, creature_id, session_id, by_id=True)
    try:
        await service.set_spawn_budget(cid, **limits)
    except KeyError as e:
        raise HTTPException(404, error_text(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"spawn": (await service.creature_status(cid) or {}).get("spawn")}


def _session_legacy_agent_response(sess) -> dict:
    """Convert a session to the legacy agent shape with full graph metadata."""
    primary = sess.creatures[0] if sess.creatures else {}
    out = dict(primary)
    out["agent_id"] = primary.get("creature_id") or primary.get("agent_id") or ""
    out["graph_id"] = sess.session_id
    out["graph_creatures"] = list(sess.creatures)
    out["graph_channels"] = list(sess.channels)
    out["graph_creature_count"] = len(sess.creatures) or 1
    if sess.has_root:
        out["has_root"] = True
    return out


def _session_legacy_terrarium_response(sess) -> dict:
    """Shape a Session into the legacy terrarium response."""
    creatures = {c.get("name", c.get("creature_id", "")): c for c in sess.creatures}
    root_status: dict = {}
    if sess.has_root:
        root_status = creatures.get("root") or next(
            (c for c in sess.creatures if c.get("is_root")),
            {},
        )
    out = {
        "terrarium_id": sess.session_id,
        "name": sess.name,
        "running": True,
        "creatures": creatures,
        "channels": sess.channels,
        "has_root": sess.has_root,
        "pwd": sess.pwd or root_status.get("pwd", ""),
    }
    if root_status:
        out["root_model"] = root_status.get("model", "")
        out["root_llm_name"] = root_status.get("llm_name", "")
        out["root_session_id"] = root_status.get("session_id", "")
        out["root_max_context"] = root_status.get("max_context", 0)
        out["root_context_window"] = root_status.get("context_window")
        out["root_compact_threshold"] = root_status.get("compact_threshold", 0)
    return out


def _list_solo_legacy_sync(service: TerrariumService) -> list[dict]:
    """Sessions with exactly one creature, in legacy agent shape."""
    out: list[dict] = []
    for listing in lifecycle.list_sessions(service):
        if listing.creatures != 1:
            continue
        full = lifecycle.get_session(service, listing.session_id)
        if full.creatures:
            out.append(_session_legacy_agent_response(full))
    return out


def _list_multi_legacy_sync(service: TerrariumService) -> list[dict]:
    """Return multi-creature sessions in the legacy terrarium shape."""
    out: list[dict] = []
    for listing in lifecycle.list_sessions(service):
        if listing.creatures < 2:
            continue
        full = lifecycle.get_session(service, listing.session_id)
        out.append(_session_legacy_terrarium_response(full))
    return out
