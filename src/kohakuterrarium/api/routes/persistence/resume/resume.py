"""Adopt a saved session locally or on a selected Laboratory worker.

The route returns the legacy instance fields plus a full ``Session`` handle.
"""

import asyncio
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import (
    get_service_factory,
)
from kohakuterrarium.api.routes.persistence.resume.artifacts import bringing_pictures
from kohakuterrarium.api.routes.persistence.resume.cluster_compensation import (
    rollback_cluster_resume,
    snapshot_controller_state,
)
from kohakuterrarium.api.routes.persistence.preflight_metadata import (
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
    read_saved_cluster_members as _read_saved_cluster_members,
    read_saved_session_id as _read_saved_session_id,
    resume_cluster as _resume_cluster_impl,
    validate_cluster_member_selection as _validate_cluster_member_selection,
)
from kohakuterrarium.api.routes.persistence.resume.limits import (
    HOST_NODE,
    ask_for_legacy_folder,
    limit_resume,
)
from kohakuterrarium.api.routes.persistence.resume.remote import (
    RemoteMirrorRollbackError,
    persist_remote_workspace_meta as _persist_remote_workspace_meta,
    worker_workspace_preflight as _worker_workspace_preflight,
)
from kohakuterrarium.api.routes.persistence.resume.request import (
    canonical_resume_path,
    partial_dirty as _partial_dirty,
    reject_lab_host_target as _reject_lab_host_target,
    resume_intent as _resume_intent,
)
from kohakuterrarium.api.routes.persistence.resume.response import (
    build_single_remote_response as _build_single_remote_response,
)
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.api.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.session.readonly.ends import saved_event_ends
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.models import saved_models
from kohakuterrarium.session.resume.images import MissingResumeImagesError
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.studio.persistence.resume import resume_session as studio_resume
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY, parse_manifest
from kohakuterrarium.terrarium.multi_node.claims import (
    IdClaim,
    choose_for_saved,
    claim_ids,
)
from kohakuterrarium.terrarium.multi_node.record import resumed_on
from kohakuterrarium.terrarium.resume.workspace import (
    WorkspaceResumeError,
    plan_workspace_resume,
    preflight_session_workspaces,
    preflight_to_dict,
    preflight_workspace_resume,
)
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.session.store.workspace_move import read_resume_workspace_meta
from kohakuterrarium.terrarium.resume.workspace_move import preview_workspace_move
from kohakuterrarium.terrarium.resume.resume import prepare_resume_workspace
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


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
    """Inspect local session workspaces without creating a runtime."""
    if req is not None and req.pwd is not None and req.workspace_overrides:
        raise HTTPException(
            status_code=422,
            detail="pwd and workspace_overrides are mutually exclusive",
        )
    path, session_dir = await read_local_preflight(folders.locate, session_name)
    if path is None:
        raise HTTPException(status_code=404, detail="Session not found")
    path = await read_local_preflight(canonical_resume_path, path, session_dir)
    requested_members = req.members if req is not None and req.members else None
    saved_members = await asyncio.to_thread(_read_saved_cluster_members, path)
    primary_sid = await asyncio.to_thread(
        _read_saved_session_id, path
    ) or normalize_session_stem(path)
    _validate_cluster_member_selection(
        requested_members,
        saved_members,
        primary_sid=primary_sid,
        primary_on_node=(
            req.on_node
            if req is not None and "on_node" in req.model_fields_set
            else None
        ),
    )
    cluster_members = requested_members or saved_members
    if cluster_members:
        if req is not None and req.workspace_overrides and len(cluster_members) > 1:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Cluster workspace overrides must be scoped by member session ID"
                ),
            )
        service = service_factory()
        host = getattr(service, "host", None)
        if host is None:
            raise HTTPException(status_code=503, detail="Lab host not configured")
        results = []
        for member in cluster_members:
            member_path = await asyncio.to_thread(
                resolve_session_path_in, member.sid, session_dir
            )
            if member_path is None:
                raise HTTPException(
                    status_code=404, detail=f"Session {member.sid!r} not found"
                )
            replacements = (req.member_workspace_overrides or {}).get(member.sid)
            member_pwd = (req.member_pwd_overrides or {}).get(member.sid)
            result = await _worker_preflight(
                work,
                service,
                member_path,
                member.on_node,
                member_pwd or req.pwd,
                replacements,
            )
            results.append({"sid": member.sid, "on_node": member.on_node, **result})
        return {
            "legacy": False,
            "ready": all(item.get("ready", False) for item in results),
            "members": results,
            "gaps": [],
        }
    on_node = req.on_node if req is not None else "_host"
    if on_node != "_host":
        service = service_factory()
        host = getattr(service, "host", None)
        if host is None:
            raise HTTPException(status_code=503, detail="Lab host not configured")
        return await _worker_preflight(
            work, service, path, on_node, req.pwd, req.workspace_overrides
        )
    chosen = await limit_resume(
        work,
        path,
        service=None,
        node=HOST_NODE,
        pwd=req.pwd if req else None,
        overrides=req.workspace_overrides if req else None,
        choose=True,
    )
    reader = partial(
        read_resume_workspace_meta,
        preview=preview_workspace_move,
        reader=metadata_reader or read_session_meta,
    )
    try:
        preflight = await read_local_preflight(
            preflight_session_workspaces, path, metadata_reader=reader
        )
    except WorkspaceResumeError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": exc.code.value, "message": str(exc)},
        ) from exc
    if preflight is None:
        meta = await read_local_preflight(reader, path)
        saved_pwd = meta.get("pwd")
        effective_pwd = chosen.pwd or saved_pwd
        ready = bool(effective_pwd and Path(effective_pwd).is_dir())
        result = {
            "legacy": True,
            "ready": ready,
            "members": [],
            "gaps": (
                []
                if ready
                else [
                    {
                        "gap_id": "legacy",
                        "saved_pwd": saved_pwd,
                        "status": "invalid" if saved_pwd else "missing",
                        "creature_ids": [],
                    }
                ]
            ),
        }
        return ask_for_legacy_folder(result, chosen)
    replacements = chosen.overrides
    pwd_override = chosen.pwd
    if pwd_override is not None:
        replacements = {
            member.creature_id: pwd_override for member in preflight.members
        }
    if replacements or chosen.closed:
        raw_manifest = (await read_local_preflight(reader, path)).get(MANIFEST_KEY)
        assert isinstance(raw_manifest, dict)
        manifest = parse_manifest(raw_manifest)
        if not replacements:
            preflight = preflight_workspace_resume(manifest, chosen.closed)
            return {"legacy": False, **preflight_to_dict(preflight)}
        try:
            plan = plan_workspace_resume(
                manifest,
                replacements,
                allow_valid_targets=pwd_override is not None,
                closed_members=chosen.closed,
            )
        except WorkspaceResumeError as exc:
            raise HTTPException(
                status_code=422,
                detail={"code": exc.code.value, "message": str(exc)},
            ) from exc
        preflight = preflight_workspace_resume(plan.manifest)
    return {"legacy": False, **preflight_to_dict(preflight)}


class ResumeRequest(BaseModel):
    """Optional target, cluster membership, and working-directory overrides.

    An omitted body targets ``"_host"`` for compatibility. Cluster resumes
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
    work: WorkFolders = Depends(get_work_folders),
):
    """Share one canonical in-flight resume and reject conflicting intents.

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
    on_node = body.on_node or "_host"
    _reject_lab_host_target(request, on_node)
    path, session_dir = await asyncio.to_thread(folders.locate, session_name)
    if path is None:
        raise HTTPException(
            status_code=404, detail=f"Session {session_name!r} not found"
        )
    path = await asyncio.to_thread(canonical_resume_path, path, session_dir)
    key = await asyncio.to_thread(session_coordination_key, path, session_dir)
    intent = _resume_intent(body)
    try:
        flight = resume_coordinator.start(
            key,
            lambda: _resume_session(
                session_name,
                request,
                body,
                path,
                session_dir,
                service_factory,
                work,
            ),
            intent=intent,
        )
    except RuntimeError as exc:
        if "conflicting resume request" in str(exc):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise
    if wait:
        return await asyncio.shield(flight.task)
    return await answer_operation(flight)


async def _resume_session(
    session_name: str,
    request: Request,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    service_factory: Callable[[], TerrariumService],
    work: WorkFolders,
):
    """Resume a saved session locally or on connected worker nodes.

    Local workspace validation finishes before the lazy service factory is
    called, so invalid resumes cannot allocate an engine runtime.
    """
    on_node = req.on_node or "_host"

    current = await asyncio.to_thread(canonical_resume_path, path, session_dir)
    if current != path:
        raise HTTPException(
            status_code=409, detail="Session successor changed; retry resume"
        )

    if on_node == "_host":
        chosen = await limit_resume(
            work,
            path,
            service=None,
            node=on_node,
            pwd=req.pwd,
            overrides=req.workspace_overrides,
        )
        try:
            await asyncio.to_thread(
                prepare_resume_workspace,
                path,
                pwd=chosen.pwd,
                workspace_overrides=chosen.overrides,
                closed_members=chosen.closed,
            )
        except WorkspaceResumeError as exc:
            status = 409 if exc.code.value == "unresolved" else 422
            raise HTTPException(
                status_code=status,
                detail={"code": exc.code.value, "message": str(exc)},
            ) from exc
        except SessionNotResumableError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        service = service_factory()
        if getattr(service, "host", None) is not None or hasattr(
            service, "connected_nodes"
        ):
            raise HTTPException(
                status_code=400,
                detail="Laboratory hosts cannot resume agents on _host; choose a worker",
            )
        try:
            session = await studio_resume(
                service,
                path,
                pwd_override=chosen.pwd,
                workspace_overrides=chosen.overrides,
                closed_members=chosen.closed,
                missing_images="error",
                image_repair_confirmation=req.image_repair_confirmation,
            )
        except MissingResumeImagesError as exc:
            raise HTTPException(status_code=409, detail=exc.report.detail()) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        instance_type = "terrarium" if len(session.creatures) > 1 else "agent"
        return {
            "instance_id": session.session_id,
            "type": instance_type,
            "session_name": session.name,
            "session": asdict(session),
        }

    service = service_factory()
    mirror = getattr(request.app.state, "session_mirror", None)
    try:
        with claim_ids(service) as claim:
            return await _resume_on_workers(
                service,
                claim,
                session_name,
                request,
                req,
                path,
                session_dir,
                on_node,
                work,
            )
    finally:
        if mirror is not None:
            mirror.settle(request)


async def _resume_on_workers(
    service: TerrariumService,
    claim: IdClaim,
    session_name: str,
    request: Request,
    req: ResumeRequest,
    path: Path,
    session_dir: Path,
    on_node: str,
    work: WorkFolders,
) -> dict:
    """Resume a saved session on ``on_node``, or each member on its own worker."""
    # Remote adoption requires both the lab transport host and a currently
    # connected target node.
    host = getattr(service, "host", None)
    connected = (
        list(service.connected_nodes()) if hasattr(service, "connected_nodes") else []
    )
    if host is None or on_node not in connected:
        raise HTTPException(
            status_code=404,
            detail=f"on_node={on_node!r} is not a connected lab node",
        )

    # Persisted cluster membership prevents a multi-worker session from being
    # resumed as an isolated singleton when the caller omits ``members``.
    requested_members = req.members or None
    saved_members = await asyncio.to_thread(_read_saved_cluster_members, path)
    primary_sid = await asyncio.to_thread(
        _read_saved_session_id, path
    ) or normalize_session_stem(path)
    _validate_cluster_member_selection(
        requested_members,
        saved_members,
        primary_sid=primary_sid,
        primary_on_node=on_node,
    )
    cluster_members = requested_members or saved_members
    if cluster_members and len(cluster_members) > 1:
        # Validate all targets before mutating workers to avoid a partially
        # resumed cluster.
        missing = [m for m in cluster_members if m.on_node not in connected]
        if missing:
            raise HTTPException(
                status_code=404,
                detail=(
                    "CF-6 cluster resume: not every member's worker is "
                    f"connected (missing: {[m.on_node for m in missing]!r}). "
                    "Reconnect every worker named in cluster_members and "
                    "retry."
                ),
            )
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
        )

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
    known = await asyncio.to_thread(saved_event_ends, path)
    mirror = getattr(request.app.state, "session_mirror", None)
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
        bring=bringing_pictures(service, mirror, work, path, on_node),
    )
    try:
        mirror_snapshot = await asyncio.to_thread(
            _persist_remote_workspace_meta, path, meta, on_node
        )
    except BaseException as exc:
        rollback_errors = await rollback_cluster_resume(
            service,
            {"single": (sid, meta, on_node)},
            [],
            [],
        )
        if rollback_errors or isinstance(exc, RemoteMirrorRollbackError):
            raise _partial_dirty(exc, rollback_errors) from exc
        if isinstance(exc, asyncio.CancelledError):
            raise
        raise HTTPException(status_code=502, detail=str(exc)) from exc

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
    resumed_on(service, sid, on_node, known)

    # Resumed creatures bypass spawn-time home and name cache population.
    # Refreshing the worker roster makes subsequent creature, history, and
    # chat lookups route to the correct node.
    list_creatures = getattr(service, "list_creatures", None)
    if callable(list_creatures):
        try:
            roster = await list_creatures()
        except asyncio.CancelledError as exc:
            rollback_errors = await rollback_cluster_resume(
                service,
                {"single": (sid, meta, on_node)},
                [],
                [],
                [mirror_snapshot],
                [controller_snapshot],
            )
            if rollback_errors:
                raise _partial_dirty(exc, rollback_errors) from exc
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
        )
        if rollback_errors or isinstance(exc, RemoteMirrorRollbackError):
            raise _partial_dirty(exc, rollback_errors) from exc
        if isinstance(exc, (HTTPException, asyncio.CancelledError)):
            raise
        raise HTTPException(status_code=502, detail=str(exc)) from exc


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
