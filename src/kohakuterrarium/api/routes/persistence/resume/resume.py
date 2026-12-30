"""Adopt a saved session locally or on a selected Laboratory worker.

The route returns the legacy instance fields plus a full ``Session`` handle.
"""

import asyncio
from collections.abc import Callable, Collection
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import (
    get_present_service,
    get_service_factory,
)
from kohakuterrarium.api.routes.persistence.resume.absent import (
    by_presence,
    expect_members,
    is_missed,
    keep_unread,
    may_return,
    note_unread,
    one_team_at_a_time,
    rejoins_teams,
    stays_away,
    who_returns,
    without_ended,
)
from kohakuterrarium.api.routes.persistence.resume.managers import opens_for_managers
from kohakuterrarium.api.routes.persistence.resume.artifacts import bringing_pictures
from kohakuterrarium.api.routes.persistence.resume.cluster_compensation import (
    record_before,
    rollback_cluster_resume,
    snapshot_controller_state,
)
from kohakuterrarium.api.routes.persistence.resume.preflight_metadata import (
    MetadataReader,
    local_metadata_reader,
    read_local_preflight,
)
from kohakuterrarium.api.routes.persistence.resume.coordinator import (
    answer_operation,
    read_operation,
    resume_coordinator,
    session_coordination_key,
)
from kohakuterrarium.api.routes.persistence.resume.remote_transfer import (
    push_and_resume_member as _push_and_resume_member,
)
from kohakuterrarium.api.routes.persistence.resume.cluster import (
    ClusterMember,
    graph_of,
    home_of,
    is_unreadable,
    members_to_resume,
    place_of,
    read_saved_cluster_members as _read_saved_cluster_members,
    read_saved_session_id as _read_saved_session_id,
    resume_cluster as _resume_cluster_impl,
    validate_cluster_member_selection as _validate_cluster_member_selection,
    with_saved_files,
    without_deleted,
    workers_of,
)
from kohakuterrarium.api.routes.persistence.resume.here import (
    check_here,
    preflight_here,
    resume_here,
)
from kohakuterrarium.api.routes.persistence.resume.limits import (
    HOST_NODE,
    ResumeFolders,
    ask_for_legacy_folder,
    limit_resume,
)
from kohakuterrarium.api.routes.persistence.resume.missed import (
    unwanted_keys,
    failed_member,
    keep_in_team,
    still_saved,
)
from kohakuterrarium.api.routes.persistence.resume.opening import when_open
from kohakuterrarium.api.routes.persistence.resume.remote import (
    RemoteMirrorRollbackError,
    persist_remote_workspace_meta as _persist_remote_workspace_meta,
    worker_workspace_preflight as _worker_workspace_preflight,
)
from kohakuterrarium.api.routes.persistence.resume.request import (
    canonical_resume_path,
    path_to_open,
    partial_dirty as _partial_dirty,
    resume_intent as _resume_intent,
)
from kohakuterrarium.api.routes.persistence.resume.rest import wait_for_the_rest
from kohakuterrarium.api.routes.persistence.resume.running import (
    Running,
    answer_raised,
    answer_running,
    is_together,
    running_members,
)
from kohakuterrarium.api.routes.persistence.resume.response import (
    build_single_remote_response as _build_single_remote_response,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.start_errors import reasons_told
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.errors import error_text
from kohakuterrarium.session.files import same_session, session_key
from kohakuterrarium.session.readonly.models import saved_models
from kohakuterrarium.session.machines.unanswered import cut_short
from kohakuterrarium.session.migrations.converting import is_old
from kohakuterrarium.session.repair.damage import shows_damage
from kohakuterrarium.terrarium.multi_node.bridges import hear_again
from kohakuterrarium.terrarium.multi_node.claims import (
    IdClaim,
    choose_for_saved,
    claim_ids,
)
from kohakuterrarium.terrarium.multi_node.record import (
    cut_off_on,
    goes_on_at,
    record_of,
    resumed_on,
    teams_changed,
)
from kohakuterrarium.studio.persistence.resume.one_at_a_time import one_resume
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import (
    listing_folder,
    normalize_session_stem,
)
from kohakuterrarium.studio.sessions.cluster.fold import sid_to_primary
from kohakuterrarium.studio.sessions.left_out import known_there
from kohakuterrarium.terrarium.multi_node.away.returns import Place
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class WorkspacePreflightRequest(BaseModel):
    """Optional execution node and candidate workspace replacements."""

    on_node: str = "_host"
    members: list[ClusterMember] | None = None
    pwd: str | None = None
    workspace_overrides: dict[str, str] | None = None
    member_workspace_overrides: dict[str, dict[str, str]] | None = None
    member_pwd_overrides: dict[str, str] | None = None


async def _worker_preflight(
    work: WorkFolders,
    service: TerrariumService,
    path: Path,
    node: str,
    pwd: str | None,
    overrides: dict[str, str] | None,
) -> dict[str, Any]:
    """Ask ``node`` whether a saved session can resume in the caller's folders."""
    chosen = await limit_resume(
        work,
        path,
        service=service,
        node=node,
        pwd=pwd,
        overrides=overrides,
        choose=True,
    )
    result = await _worker_workspace_preflight(
        service.host,
        path,
        node,
        replacements=chosen.overrides,
        pwd_override=chosen.pwd,
        closed_members=chosen.closed,
        require_ready=False,
    )
    return ask_for_legacy_folder(result, chosen)


@router.post("/{session_name}/resume/preflight")
async def preflight_resume(
    session_name: str,
    req: WorkspacePreflightRequest | None = None,
    folders: SessionFolders = Depends(get_session_folders),
    service_factory: Callable[[], TerrariumService] = Depends(get_service_factory),
    metadata_reader: MetadataReader | None = Depends(local_metadata_reader),
    work: WorkFolders = Depends(get_work_folders),
) -> dict[str, Any]:
    """Inspect local session workspaces without creating a runtime.

    ``converts`` says that the resume brings the session into the present format first.
    """
    if req is not None and req.pwd is not None and req.workspace_overrides:
        raise HTTPException(
            status_code=422,
            detail="pwd and workspace_overrides are mutually exclusive",
        )
    return await when_open(
        lambda: _preflight(
            session_name, req, folders, service_factory, metadata_reader, work
        )
    )


async def _preflight(
    session_name: str,
    req: WorkspacePreflightRequest | None,
    folders: SessionFolders,
    service_factory: Callable[[], TerrariumService],
    metadata_reader: MetadataReader | None,
    work: WorkFolders,
) -> dict[str, Any]:
    path, session_dir = await read_local_preflight(folders.locate, session_name)
    if path is None:
        raise HTTPException(status_code=404, detail="Session not found")
    path, is_other = await read_local_preflight(path_to_open, path, session_dir)
    converts = await asyncio.to_thread(is_old, path)
    checked = await _check_workspaces(
        path, session_dir, is_other, req, service_factory, metadata_reader, work
    )
    return checked | {"converts": converts}


async def _check_workspaces(
    path: Path,
    session_dir: Path,
    is_other: bool,
    req: WorkspacePreflightRequest | None,
    service_factory: Callable[[], TerrariumService],
    metadata_reader: MetadataReader | None,
    work: WorkFolders,
) -> dict[str, Any]:
    requested_members = req.members if req is not None and req.members else None
    on_node = None if is_other else _chosen_node(req)
    saved_members = await asyncio.to_thread(_read_saved_cluster_members, path)
    primary_sid = await asyncio.to_thread(
        _read_saved_session_id, path
    ) or normalize_session_stem(path)
    requested_members, saved_members = await asyncio.to_thread(
        without_deleted,
        requested_members,
        saved_members,
        primary_sid=primary_sid,
        find=lambda name: resolve_session_path_in(name, session_dir),
    )
    _validate_cluster_member_selection(
        requested_members,
        saved_members,
        primary_sid=primary_sid,
        primary_on_node=on_node if requested_members else None,
    )
    service = service_factory() if requested_members or saved_members else None
    cluster_members = members_to_resume(
        with_saved_files(requested_members, saved_members),
        saved_members,
        primary_sid=primary_sid,
        on_node=on_node,
    )
    if cluster_members:
        cluster_members, absent = by_presence(
            cluster_members,
            saved_members,
            running={},
            connected=[HOST_NODE, *workers_of(service)],
            chosen=on_node,
        )
        on_node = on_node or home_of(saved_members, primary_sid)
    if cluster_members:
        if req is not None and req.workspace_overrides and len(cluster_members) > 1:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Cluster workspace overrides must be scoped by member session ID"
                ),
            )
        results = []
        for member in cluster_members:
            saved_path = await asyncio.to_thread(
                resolve_session_path_in, member.file or member.sid, session_dir
            )
            if saved_path is None:
                raise HTTPException(
                    status_code=404, detail=f"Session {member.sid!r} not found"
                )
            replacements = (req.member_workspace_overrides or {}).get(member.sid)
            member_pwd = (req.member_pwd_overrides or {}).get(member.sid)
            folder = member_pwd or req.pwd
            try:
                if member.on_node == HOST_NODE:
                    result = await preflight_here(
                        work, saved_path, pwd=folder, overrides=replacements
                    )
                else:
                    result = await _worker_preflight(
                        work, service, saved_path, member.on_node, folder, replacements
                    )
            except Exception as exc:
                if member.sid == primary_sid or not shows_damage(exc):
                    raise
                # The others open without it, and the team says why.
                absent.append(member)
                continue
            results.append({"sid": member.sid, "on_node": member.on_node, **result})
        # A resume names every member; those that are away have nothing to ask for.
        away = [{"sid": one.sid, "on_node": one.on_node} for one in absent]
        return {
            "legacy": False,
            "ready": all(item.get("ready", False) for item in results),
            "members": results + [one | {"ready": True, "gaps": []} for one in away],
            "gaps": [],
        }
    if on_node not in (None, HOST_NODE):
        return await _worker_preflight(
            work, service_factory(), path, on_node, req.pwd, req.workspace_overrides
        )
    return await preflight_here(
        work,
        path,
        pwd=req.pwd if req else None,
        overrides=req.workspace_overrides if req else None,
        metadata_reader=metadata_reader,
    )


def _chosen_node(req: BaseModel | None) -> str | None:
    """The machine a request names, ``None`` when it leaves that to the session."""
    chosen = req is not None and "on_node" in req.model_fields_set
    return (req.on_node or HOST_NODE) if chosen else None


class ResumeRequest(BaseModel):
    """Optional target, cluster membership, and working-directory overrides.

    Without ``on_node`` a member of a team resumes on its machine, any other session
    on this computer. Cluster resumes
    require one ``(sid, on_node)`` pair per member so each worker adopts its
    own store before the host relinks them. Persisted ``cluster_members``
    metadata supplies the list when the caller does not.
    """

    on_node: str = "_host"
    members: list[ClusterMember] | None = None
    # Explicit compatibility override: broadcast one directory to the team.
    pwd: str | None = None
    # Preferred modern form: only named creatures/path groups are replaced.
    workspace_overrides: dict[str, str] | None = None
    # Cluster form: member session id -> that node's targeted replacements.
    member_workspace_overrides: dict[str, dict[str, str]] | None = None
    member_pwd_overrides: dict[str, str] | None = None
    image_repair_confirmation: str | None = Field(default=None, max_length=24)
    member_image_repair_confirmations: dict[str, str] | None = None


@router.post("/{session_name}/resume")
async def resume_session(
    session_name: str,
    request: Request,
    req: ResumeRequest | None = None,
    wait: bool = True,
    operation: str | None = None,
    folders: SessionFolders = Depends(get_session_folders),
    service_factory: Callable[[], TerrariumService] = Depends(get_service_factory),
    present: TerrariumService | None = Depends(get_present_service),
    work: WorkFolders = Depends(get_work_folders),
):
    """Resume a session once, for all who ask for it.

    A session that runs already is the answer as it is, with ``already_running``, and
    so it is for who asks for it differently while it is being resumed.

    With ``wait=false`` the resume runs on after the response: a 202 carries
    the operation id and its progress, and the same request with
    ``operation=<id>`` reads on until it returns the result or the failure.
    """
    if operation is not None:
        return await answer_operation(read_operation(operation))
    body = req or ResumeRequest()
    if body.pwd is not None and body.workspace_overrides:
        raise HTTPException(
            status_code=422,
            detail="pwd and workspace_overrides are mutually exclusive",
        )
    path, session_dir, key, is_other = await when_open(
        lambda: _locate(folders, session_name)
    )
    if is_other:
        # The machine that was named is that of the one that cannot be read.
        named = body.model_dump(exclude_unset=True, exclude={"on_node"})
        body = ResumeRequest(**named)
    intent = _resume_intent(body)

    async def resumed():
        with reasons_told():
            return await when_open(
                lambda: _resume_session(
                    session_name,
                    request,
                    body,
                    path,
                    session_dir,
                    service_factory,
                    work,
                    present,
                )
            )

    try:
        flight = resume_coordinator.start(
            key,
            resumed,
            intent=intent,
            in_turn=True,
        )
    except RuntimeError as exc:
        if "conflicting resume request" in str(exc):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise
    if wait:
        return await asyncio.shield(flight.task)
    return await answer_operation(flight)


async def _locate(
    folders: SessionFolders, session_name: str
) -> tuple[Path, Path, str, bool]:
    """The file to resume, its session folder, the key its resumes share, and whether it
    is another one of the team."""
    path, session_dir = await asyncio.to_thread(folders.locate, session_name)
    if path is None:
        raise HTTPException(
            status_code=404, detail=f"Session {session_name!r} not found"
        )
    path, is_other = await asyncio.to_thread(path_to_open, path, session_dir)
    key = await asyncio.to_thread(session_coordination_key, path, session_dir)
    return path, session_dir, key, is_other


async def _resume_session(
    session_name: str,
    request: Request,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    service_factory: Callable[[], TerrariumService],
    work: WorkFolders,
    present: TerrariumService | None = None,
    *,
    by_itself: bool = False,
    left_out: Collection[Place] = (),
    due: Place | None = None,
):
    """Resume a saved session, with those of its team whose machine is connected.

    The answer names the creatures that are missing as ``absent``. ``by_itself``:
    nobody asked for it, so what was stopped or ended stays so, and members at
    ``left_out`` that do not run are not resumed. A team that comes back for the
    session at ``due`` stays as it is once that is not missed any more. The folders of a
    session here are checked before ``service_factory`` is called, so an invalid
    resume starts no engine. ``present`` is the service that exists without it.
    """
    path = await _file_in_use(path, session_dir)
    if not by_itself:
        answer = await answer_raised(service_factory, path, session_dir)
        if answer is not None:
            return answer
    chosen = _chosen_node(req)
    try:
        team = await _team_of(path, req, chosen, session_dir)
    except HTTPException as exc:
        if not is_unreadable(exc):
            raise
        # Whoever deletes it is waited for.
        async with one_resume(path):
            if not await asyncio.to_thread(path.is_file):
                gone = f"Session {session_name!r} not found"
                raise HTTPException(status_code=404, detail=gone) from exc
            team = await _team_of(path, req, chosen, session_dir)
    requested, saved, primary_sid = team
    members = members_to_resume(
        requested, saved, primary_sid=primary_sid, on_node=chosen
    )
    on_node = chosen or home_of(members, primary_sid) or HOST_NODE
    if len(members or ()) < 2:
        async with one_resume(path):
            path = await _file_in_use(path, session_dir)
            if by_itself and not await _still_returns(present, path, on_node):
                return {}
            return await _resume_present(
                session_name,
                request,
                req,
                path,
                session_dir,
                service_factory,
                work,
                present,
                members,
                primary_sid,
                on_node,
                {},
            )
    service = service_factory()
    unread: dict[Place, tuple[Path, Exception]] = {}
    # A team that comes back by itself is not resumed again by who asks for it.
    async with one_team_at_a_time(service):
        with record_of(service).gathers():
            while True:
                try:
                    answer = await _resume_team(
                        session_name,
                        request,
                        req,
                        path,
                        session_dir,
                        service,
                        work,
                        members,
                        saved,
                        primary_sid,
                        on_node,
                        chosen,
                        by_itself,
                        {*left_out, *unread},
                        due,
                    )
                    break
                except Exception as exc:
                    # The others open without a member whose file cannot be read.
                    member = failed_member(exc)
                    if by_itself or member is None or not shows_damage(exc):
                        raise
                    if member.sid == primary_sid or place_of(member) in unread:
                        raise
                    file = await asyncio.to_thread(
                        resolve_session_path_in, member.file or member.sid, session_dir
                    )
                    unread[place_of(member)] = file or path, exc
            if unread:
                answer["absent"] = await note_unread(
                    service, answer["instance_id"], unread
                )
        # What the first members hear waited for the others.
        if record_of(service).unheard:
            await hear_again(service)
        return answer


async def _file_in_use(path: Path, session_dir: Path) -> Path:
    """The file a session is in now, which a resume may have converted meanwhile.

    Raises 409 when it goes on as another session.
    """
    current = await asyncio.to_thread(canonical_resume_path, path, session_dir)
    if not same_session(current, path):
        raise HTTPException(
            status_code=409, detail="Session successor changed; retry resume"
        )
    return current


async def _still_returns(service: Any, path: Path, node: str) -> bool:
    """Whether nobody resumed, stopped or ended a session that is to come back alone."""
    if cut_off_on(service, normalize_session_stem(path)) != node:
        return False
    if (node, normalize_session_stem(path)) in record_of(service).returns.given_up:
        return False
    return not await stays_away(service, path, node)


async def _resume_team(
    session_name: str,
    request: Any,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    service: TerrariumService,
    work: WorkFolders,
    members: list[ClusterMember],
    saved: list[ClusterMember] | None,
    primary_sid: str,
    on_node: str,
    chosen: str | None,
    by_itself: bool,
    left_out: Collection[Place],
    due: Place | None,
) -> dict[str, Any]:
    """Resume those of a team whose machine is connected; the others are expected.

    A member that is being resumed on its own is waited for.
    """

    def file_of(member: ClusterMember) -> Path | None:
        return resolve_session_path_in(member.file or member.sid, session_dir)

    def files() -> list[Path]:
        return [path for one in members if (path := file_of(one)) is not None]

    async with one_resume(path, *await asyncio.to_thread(files)):
        path = await _file_in_use(path, session_dir)
        if due is not None and not is_missed(service, due):
            return {}
        return await _resume_who_is_there(
            session_name,
            request,
            req,
            path,
            session_dir,
            service,
            work,
            members,
            saved,
            primary_sid,
            on_node,
            chosen,
            by_itself,
            left_out,
            file_of,
        )


async def _resume_who_is_there(
    session_name: str,
    request: Any,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    service: TerrariumService,
    work: WorkFolders,
    members: list[ClusterMember],
    saved: list[ClusterMember] | None,
    primary_sid: str,
    on_node: str,
    chosen: str | None,
    by_itself: bool,
    left_out: Collection[Place],
    file_of: Callable[[ClusterMember], Path | None],
) -> dict[str, Any]:
    """The part of :func:`_resume_team` while nobody else resumes one of its members."""
    running = await running_members(service, members, session_dir)
    there, absent = by_presence(
        members,
        saved,
        running=running,
        connected=[HOST_NODE, *workers_of(service)],
        chosen=chosen,
    )
    notes = record_of(service).removed_creatures
    if by_itself:
        there, absent = await who_returns(service, there, absent, running, file_of)
        left_out = {*left_out, *record_of(service).returns.given_up}
        there = [o for o in there if o.sid in running or place_of(o) not in left_out]
        if not there:
            return {}
    else:
        there = await without_ended(there, running, path, file_of)
        there = [o for o in there if o.sid in running or place_of(o) not in left_out]
        if not running:
            notes.withdraw_sessions({graph_of(one) for one in absent})
    if there and home_of(there, primary_sid) is None:
        # It is away, or stays so: the others resume, led by the first of them.
        primary_sid = there[0].sid
        path = await asyncio.to_thread(file_of, there[0])
    returning = {graph_of(one) for one in there}
    # A team that runs already is shown all the time.
    parted = returning if absent and not running else ()
    with record_of(service).assembles(parted):
        with notes.returning(returning if by_itself else ()):
            answer = await _resume_present(
                session_name,
                request,
                _without(req, there, members),
                path,
                session_dir,
                lambda: service,
                work,
                service,
                there,
                primary_sid,
                home_of(there, primary_sid) or on_node,
                running,
            )
        if absent:
            answer["absent"] = await expect_members(
                service,
                answer["instance_id"],
                absent,
                session_dir,
                resumed=[one["sid"] for one in answer.get("cluster_members", ())],
            )
    known = {one.sid for one in (*there, *absent)}
    if left := [one for one in members if one.sid not in known]:
        await keep_unread(service, answer["instance_id"], left, file_of)
    if absent:
        # The team is called after its first part, also after an absent one.
        lead = sid_to_primary(service).get(answer["instance_id"])
        if lead is not None:
            answer["instance_id"] = answer["session"]["session_id"] = lead
    teams = getattr(service, "saved_teams", None)
    if teams is not None and len(there) + len(absent) < len(members):
        teams.check(running.get(one.sid, (graph_of(one),))[0] for one in there)
    return answer


def _without(
    req: ResumeRequest, there: list[ClusterMember], members: list[ClusterMember]
) -> ResumeRequest:
    """The request for the members that are ``there``, one alone as a plain session."""
    if len(there) == len(members):
        return req
    sids = {one.sid for one in there}
    folders, targets, images = (
        {sid: value for sid, value in (values or {}).items() if sid in sids}
        for values in (
            req.member_pwd_overrides,
            req.member_workspace_overrides,
            req.member_image_repair_confirmations,
        )
    )
    changes: dict[str, Any] = {
        "member_pwd_overrides": folders,
        "member_workspace_overrides": targets,
        "member_image_repair_confirmations": images,
    }
    if len(there) == 1:
        sid = there[0].sid
        changes["pwd"] = folders.get(sid) or req.pwd
        changes["workspace_overrides"] = targets.get(sid) or req.workspace_overrides
        changes["image_repair_confirmation"] = (
            images.get(sid) or req.image_repair_confirmation
        )
    return req.model_copy(update=changes)


def _folder_of(service: TerrariumService, path: Path) -> Path:
    """The session folder of a file; the first administrator's may be in the shared one."""
    own = service.mirror.folder.parent
    return own if Path(path).is_relative_to(own) else listing_folder(path)


@opens_for_managers
async def _open_for_manager(
    service: TerrariumService,
    path: Path,
    node: str | None,
    work: WorkFolders,
    folder: str,
) -> None:
    """Resume a saved session on ``node``, or with its team where that was."""
    wanted = ResumeRequest(on_node=node, **({"pwd": folder} if folder else {}))
    session_dir = _folder_of(service, path)
    path = await when_open(
        lambda: asyncio.to_thread(canonical_resume_path, path, session_dir)
    )
    await when_open(
        lambda: _resume_session(
            normalize_session_stem(path),
            object(),
            wanted,
            path,
            session_dir,
            lambda: service,
            work,
            service,
        )
    )


@rejoins_teams
async def _rejoin_team(
    service: TerrariumService,
    path: Path,
    work: WorkFolders,
    due: Place | None = None,
) -> dict[Place, Exception]:
    """Bring a saved session and those of its team that run or can together again.

    One without a team comes back when it ended with the process of its machine.
    A member that fails holds up none of the others; gives those, each with its error.
    ``due`` is the session of a worker that all this is for, if there is one.
    """
    session_dir = _folder_of(service, path)
    path = await when_open(
        lambda: asyncio.to_thread(canonical_resume_path, path, session_dir)
    )
    request, graph_id = ResumeRequest(), normalize_session_stem(path)
    cut_place = (HOST_NODE, graph_id)
    members = await asyncio.to_thread(_read_saved_cluster_members, path) or []
    if len(members) < 2:
        node = cut_off_on(service, graph_id)
        if node is None:
            return {}
        request, cut_place = ResumeRequest(on_node=node), (node, graph_id)
    returns = record_of(service).returns
    missed: dict[Place, Exception] = {}
    files = await asyncio.to_thread(_files_by_key, members, session_dir)
    files = files or {session_key(path): (cut_place, path)}
    ran = await _saved_places_of_running(service, members, session_dir)
    stopped: set[Place] = set()
    while True:
        try:
            await when_open(
                lambda: _resume_session(
                    graph_id,
                    object(),
                    request,
                    path,
                    session_dir,
                    lambda: service,
                    work,
                    service,
                    by_itself=True,
                    left_out=missed.keys() | stopped,
                    due=due,
                )
            )
            break
        except Exception as exc:  # noqa: BLE001 - told for each member it kept away
            # The others come back also without it.
            due = None
            if keys := unwanted_keys(exc):
                asked = [one for key, one in files.items() if key in keys]
                async with one_resume(*(file for _place, file in asked)):
                    # A deletion that failed leaves a session that did not come back.
                    missed |= {
                        place: exc
                        for place, file in asked
                        if place not in returns.given_up and file.exists()
                    }
                # Who ran before this and does not now was stopped along with it.
                stopped |= ran - await _saved_places_of_running(
                    service, members, session_dir
                )
                out = missed.keys() | returns.given_up | stopped
                left = [
                    file
                    for place, file in files.values()
                    if place not in out and file.exists()
                ]
                if not left:
                    break
                if path not in left:
                    path, graph_id = left[0], normalize_session_stem(left[0])
                continue
            member = failed_member(exc)
            if member is None or place_of(member) in missed:
                if len(members) < 2:
                    raise
                for one in await _still_missing(service, members, session_dir):
                    if one not in returns.given_up:
                        missed.setdefault(one, exc)
                break
            missed[place_of(member)] = exc
    missed = still_saved(service, missed)
    if len(members) > 1:
        places = await _running_places(service, members, session_dir)
        given_up = returns.given_up & {place_of(one) for one in members}
        keep_in_team(service, missed.keys() | given_up, places)
        places_of_files = dict(files.values())
        unread = {
            place: (places_of_files[place], exc)
            for place, exc in missed.items()
            if place[0] == HOST_NODE and place in places_of_files and shows_damage(exc)
        }
        if unread and places:
            await note_unread(service, min(places)[1], unread)
    return missed


async def _running_places(
    service: TerrariumService, members: list[ClusterMember], session_dir: Path
) -> set[Place]:
    """Where those of the members are that run now."""
    running = await running_members(service, members, session_dir)
    return {(node, graph) for graph, node in running.values()}


async def _saved_places_of_running(
    service: TerrariumService, members: list[ClusterMember], session_dir: Path
) -> set[Place]:
    """Those of the members that run now, as :func:`place_of` names them."""
    running = await running_members(service, members, session_dir)
    return {place_of(one) for one in members if one.sid in running}


def _files_by_key(
    members: list[ClusterMember], session_dir: Path
) -> dict[str, tuple[Place, Path]]:
    """Where each member that is saved ran, and its file (requires blocking)."""
    files = {
        place_of(one): resolve_session_path_in(one.file or one.sid, session_dir)
        for one in members
    }
    return {
        session_key(path): (one, path)
        for one, path in files.items()
        if path is not None
    }


async def _still_missing(
    service: TerrariumService, members: list[ClusterMember], session_dir: Path
) -> list[Place]:
    """Where the members ran that could be there again and are not."""
    running = await running_members(service, members, session_dir)
    missing = []
    for one in members:
        if one.sid in running or one.on_node not in (HOST_NODE, *workers_of(service)):
            continue
        path = await asyncio.to_thread(
            resolve_session_path_in, one.file or one.sid, session_dir
        )
        if path is None or await may_return(service, path, one.on_node):
            missing.append(place_of(one))
    return missing


async def _resume_present(
    session_name: str,
    request: Any,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    service_factory: Callable[[], TerrariumService],
    work: WorkFolders,
    present: TerrariumService | None,
    members: list[ClusterMember] | None,
    primary_sid: str,
    on_node: str,
    running: Running,
) -> dict[str, Any]:
    """Resume one session, or ``members``, on machines that are connected."""
    # A resume of one session here allocates no engine before its folders are checked.
    service = None if on_node == HOST_NODE and not members else service_factory()
    asked = present if service is None else service
    if asked is not None and is_together(asked, members, running):
        answer = await answer_running(asked, path)
        if answer is not None:
            return answer
    try:
        if on_node == HOST_NODE and len(members or ()) < 2:
            chosen = await _folders_here(work, path, req)
            service = service_factory()
            return await _resume_alone_here(service, request, req, path, chosen, work)
        with claim_ids(service) as claim:
            answer = await _resume_with_workers(
                service,
                claim,
                members,
                primary_sid,
                session_name,
                request,
                req,
                path,
                session_dir,
                on_node,
                work,
                running,
            )
            await hear_again(service)
            return answer
    finally:
        # The files name their machines from now on.
        if (mirror := getattr(service, "mirror", None)) is not None:
            mirror.settle(request)
        teams_changed(service)


async def _team_of(
    path: Path, req: ResumeRequest, on_node: str | None, session_dir: Path
) -> tuple[list[ClusterMember] | None, list[ClusterMember] | None, str]:
    """The members a resume names, those the file names, and its own session id."""
    requested = req.members or None
    saved = await asyncio.to_thread(_read_saved_cluster_members, path)
    primary_sid = await asyncio.to_thread(
        _read_saved_session_id, path
    ) or normalize_session_stem(path)
    requested, saved = await asyncio.to_thread(
        without_deleted,
        requested,
        saved,
        primary_sid=primary_sid,
        find=lambda name: resolve_session_path_in(name, session_dir),
    )
    _validate_cluster_member_selection(
        requested,
        saved,
        primary_sid=primary_sid,
        primary_on_node=on_node if requested else None,
    )
    return with_saved_files(requested, saved), saved, primary_sid


async def _folders_here(
    work: WorkFolders, path: Path, req: ResumeRequest
) -> ResumeFolders:
    """The folders to resume in on this computer; raises when they do not do."""
    chosen = await limit_resume(
        work,
        path,
        service=None,
        node=HOST_NODE,
        pwd=req.pwd,
        overrides=req.workspace_overrides,
    )
    await check_here(path, chosen)
    return chosen


async def _resume_alone_here(
    service: TerrariumService,
    request: Request,
    req: ResumeRequest,
    path: Path,
    chosen: ResumeFolders,
    work: WorkFolders,
) -> dict[str, Any]:
    with claim_ids(service) as claim:
        claim.resumes.add(normalize_session_stem(path))
        session = await resume_here(
            service,
            request,
            path,
            chosen,
            work=work,
            image_repair_confirmation=req.image_repair_confirmation,
        )
    if record_of(service).worker_of(session.session_id):
        resumed_on(service, session.session_id, HOST_NODE)
    return {
        "instance_id": session.session_id,
        "type": "terrarium" if len(session.creatures) > 1 else "agent",
        "session_name": session.name,
        "session": asdict(session),
    }


async def _resume_with_workers(
    service: TerrariumService,
    claim: IdClaim,
    cluster_members: list[ClusterMember] | None,
    primary_sid: str,
    session_name: str,
    request: Request,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    on_node: str,
    work: WorkFolders,
    running: Running,
) -> dict:
    """Resume a saved session on ``on_node``, or each member on its own machine."""
    # Remote adoption requires both the lab transport host and a currently
    # connected target node.
    host = getattr(service, "host", None)
    connected = [HOST_NODE, *workers_of(service)]
    if host is None or on_node not in connected:
        raise HTTPException(
            status_code=404,
            detail=f"on_node={on_node!r} is not a connected lab node",
        )

    if cluster_members and len(cluster_members) > 1:
        return await _resume_cluster(
            service,
            claim,
            request,
            host,
            cluster_members,
            on_node,
            session_name,
            primary_sid=primary_sid,
            session_dir=session_dir,
            pwd_override=req.pwd,
            workspace_overrides=req.workspace_overrides,
            member_workspace_overrides=req.member_workspace_overrides,
            member_pwd_overrides=req.member_pwd_overrides,
            member_image_repair_confirmations=req.member_image_repair_confirmations,
            work=work,
            running=running,
        )

    await wait_for_the_rest(service, path)
    chosen = await limit_resume(
        work,
        path,
        service=service,
        node=on_node,
        pwd=req.pwd,
        overrides=req.workspace_overrides,
    )
    await _worker_workspace_preflight(
        host,
        path,
        on_node,
        replacements=chosen.overrides,
        pwd_override=chosen.pwd,
        closed_members=chosen.closed,
    )
    choose = await asyncio.to_thread(choose_for_saved, path)
    models = await asyncio.to_thread(saved_models, path)
    cut = await asyncio.to_thread(cut_short, path, on_node, workers_of(service))
    known: dict[str, dict[str, int] | None] = {}
    records = {"single": record_before(service, path)}
    (
        sid,
        meta,
        worker_pwd_exists,
        remote_session_path,
        worker_creatures,
    ) = await _push_and_resume_member(
        host=host,
        request=request,
        path=path,
        on_node=on_node,
        pwd_override=chosen.pwd,
        workspace_overrides=chosen.overrides,
        closed_members=chosen.closed,
        image_repair_confirmation=req.image_repair_confirmation,
        taken_ids=await claim.take(
            on_node, choose, resumes=normalize_session_stem(path)
        ),
        models=models,
        mirror=service.mirror,
        cut=cut,
        goes_on=goes_on_at(service, normalize_session_stem(path), on_node),
        known_parts=await known_there(service, path),
        bring=bringing_pictures(service, service.mirror, work, path, on_node),
        counted=partial(known.__setitem__, on_node),
    )
    try:
        mirror_snapshot = await asyncio.to_thread(
            _persist_remote_workspace_meta,
            path,
            meta,
            on_node,
            ends=known.get(on_node),
            leaves_team=not cluster_members,
        )
    except BaseException as exc:
        rollback_errors = await rollback_cluster_resume(
            service,
            {"single": (sid, meta, on_node)},
            [],
            [],
            records=records,
        )
        if isinstance(exc, asyncio.CancelledError):
            raise
        if rollback_errors or isinstance(exc, RemoteMirrorRollbackError):
            raise _partial_dirty(exc, rollback_errors) from exc
        raise HTTPException(status_code=502, detail=error_text(exc)) from exc

    resumed_creatures: list[dict] = [
        {**creature, "home_node": on_node} for creature in worker_creatures
    ]
    snapshot_creature_ids = [
        str(creature["creature_id"])
        for creature in resumed_creatures
        if creature.get("creature_id")
    ] or [str(agent) for agent in (meta.get("agents") or []) if agent]
    # Capture controller state before list_creatures() can refresh routing.
    controller_snapshot = snapshot_controller_state(
        service,
        sid,
        snapshot_creature_ids,
    )
    resumed_on(service, sid, on_node, known.get(on_node))

    # Resumed creatures bypass spawn-time home and name cache population.
    # Refreshing the worker roster makes subsequent creature, history, and
    # chat lookups route to the correct node.
    list_creatures = getattr(service, "list_creatures", None)
    if callable(list_creatures):
        try:
            roster = await list_creatures(nodes={on_node})
        except asyncio.CancelledError:
            await rollback_cluster_resume(
                service,
                {"single": (sid, meta, on_node)},
                [],
                [],
                [mirror_snapshot],
                [controller_snapshot],
                records=records,
            )
            raise
        except Exception:  # pragma: no cover - defensive
            roster = ()
        refreshed_creatures: list[dict] = []
        for c in roster:
            if getattr(c, "graph_id", None) != sid:
                continue
            refreshed_creatures.append(
                {
                    "creature_id": c.creature_id,
                    "name": c.name,
                    "home_node": on_node,
                    "running": getattr(c, "is_running", True),
                    "is_privileged": getattr(c, "is_privileged", False),
                }
            )
        if refreshed_creatures:
            resumed_creatures = refreshed_creatures

    try:
        return _build_single_remote_response(
            service,
            sid=sid,
            meta=meta,
            on_node=on_node,
            path=path,
            session_name=session_name,
            worker_pwd_exists=worker_pwd_exists,
            remote_session_path=remote_session_path,
            resumed_creatures=resumed_creatures,
        )
    except BaseException as exc:
        rollback_errors = await rollback_cluster_resume(
            service,
            {"single": (sid, meta, on_node)},
            [sid],
            [],
            [mirror_snapshot],
            [controller_snapshot],
            records=records,
        )
        if isinstance(exc, asyncio.CancelledError):
            raise
        if rollback_errors or isinstance(exc, RemoteMirrorRollbackError):
            raise _partial_dirty(exc, rollback_errors) from exc
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=502, detail=error_text(exc)) from exc


async def _resume_cluster(*args, **kwargs) -> dict:
    """Resume a cluster while preserving route-level monkeypatch boundaries."""
    return await _resume_cluster_impl(
        *args,
        **kwargs,
        resolve_session_path=resolve_session_path_in,
        worker_workspace_preflight=_worker_workspace_preflight,
        push_and_resume_member=_push_and_resume_member,
        persist_remote_workspace_meta=_persist_remote_workspace_meta,
        partial_dirty=_partial_dirty,
        remote_mirror_rollback_error=RemoteMirrorRollbackError,
    )
