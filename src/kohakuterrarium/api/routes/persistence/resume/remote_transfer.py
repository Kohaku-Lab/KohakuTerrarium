"""Transfer and adopt saved session stores on Laboratory workers."""

import asyncio
import sqlite3
from collections.abc import Awaitable, Callable, Collection, Mapping
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from kohakuterrarium.api.routes.persistence.resume.artifacts import send_artifacts
from kohakuterrarium.errors import error_text
from kohakuterrarium.laboratory._internal.protocol import (
    SEGMENTED_SESSIONS_SINCE,
    host_can_serve,
    too_old,
)
from kohakuterrarium.laboratory.file_transfer import (
    FileTransferSourceError,
    stream_write_path,
)
from kohakuterrarium.machines.passing import WorkerBusyError
from kohakuterrarium.session.building import building_name
from kohakuterrarium.session.drives.migration_lock import drive_sidecar_path
from kohakuterrarium.session.migrations.v4.copying import copy_drives
from kohakuterrarium.session.own.resuming import known_of
from kohakuterrarium.session.readonly.ends import saved_event_ends
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.held import held_off_loop
from kohakuterrarium.session.resume.staged import staged_path
from kohakuterrarium.session.run_sync.leave_out import (
    discard,
    whole_copy,
    without_runs,
)
from kohakuterrarium.session.mirror.writer import SessionMirrorWriter
from kohakuterrarium.studio.persistence.resume.one_at_a_time import (
    GaveWayError,
    giving_way,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.module_defaults import guard_defaults
from kohakuterrarium.terrarium.service.limited import addressed
from kohakuterrarium.terrarium.service.node.calls import NodeLink, hear_job
from kohakuterrarium.terrarium.service.node.jobs import job_result
from kohakuterrarium.terrarium.service.node.unanswered import told
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# After this the worker gets no more logins for a resume that still runs.
LONGEST_RESUME_SECONDS = 3600.0


async def _resume_on_worker(
    host: Any, on_node: str, verb: str, body: dict[str, Any]
) -> Any:
    """Have ``on_node`` adopt a transferred session, however long that takes.

    A worker without jobs for this answers the request itself. A caller that leaves
    early undoes the resume by its token, which stops the job too.
    """
    # The worker may need logins of this host until the creatures are built.
    building = host.expect(
        on_node, "terrarium.session", "resume", body, within=LONGEST_RESUME_SECONDS
    )
    try:
        answer = await host.request(
            to_node=on_node,
            namespace="terrarium.session",
            type=verb,
            body={**body, "as_job": True},
            timeout=60.0,
        )
        if not isinstance(answer, dict) or "job" not in answer:
            return answer
        link = NodeLink(host, on_node)
        return job_result(await hear_job(link, link.named(answer["job"])))
    finally:
        building.close()


async def _send_file(host: Any, on_node: str, rel: str, path: Path) -> None:
    """Send a saved session, which waits for no conversation of a sub-agent.

    Those stay readable in the file here.
    """
    light = None
    try:
        light = await asyncio.to_thread(without_runs, path)
    except Exception as exc:
        logger.warning("session sent with its sub-agent runs", error=error_text(exc))
    if light is None:
        try:
            light = await asyncio.to_thread(whole_copy, path)
        except sqlite3.Error as exc:
            raise FileTransferSourceError(error_text(exc)) from exc
    try:
        await stream_write_path(host, on_node, "config://", rel, light or path)
    finally:
        if light is not None:
            await asyncio.to_thread(discard, light)


async def _send_drives(host: Any, on_node: str, rel: str, path: Path) -> None:
    """Send the Drives beside a saved session; one whose Drives are damaged goes without."""
    building = building_name(path)
    try:
        drives = await asyncio.to_thread(copy_drives, path, building)
    except sqlite3.Error as exc:
        logger.warning("session sent without its drives", error=error_text(exc))
        drives = None
    try:
        if drives is not None:
            there = drive_sidecar_path(rel)
            await stream_write_path(host, on_node, "config://", there, drives)
    finally:
        await asyncio.to_thread(discard, Path(drive_sidecar_path(building)))


async def push_and_resume_member(
    *,
    host,
    request: Any,
    path: Path,
    on_node: str,
    pwd_override: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    image_repair_confirmation: str | None = None,
    member_id: str | None = None,
    taken_ids: Collection[str] = (),
    closed_members: Collection[str] = (),
    models: Collection[str] = (),
    mirror: SessionMirrorWriter | None = None,
    bring: Callable[[], Awaitable[None]] | None = None,
    cut: Mapping[str, Any] | None = None,
    goes_on: bool = False,
    known_parts: Collection[str] = (),
    counted: Callable[[dict[str, int] | None], None] | None = None,
) -> tuple[str, dict, bool | None, str, list[dict[str, Any]]]:
    """Transfer one saved store and return its adopted worker identity.

    The worker's graph takes the saved session's name, so what it records next
    is mirrored into the same saved file, and only from that worker. ``taken_ids``
    are creature ids in use on other workers, which this one then does not give out.
    ``models`` are the selectors of its creatures, whose logins the worker may need.
    ``bring`` puts pictures that the sent history names beside the saved store.
    ``cut`` names the machine that may have been answering in it. With ``goes_on`` a
    turn that ended with the worker's last process goes on without being asked to.
    ``known_parts`` are those of the session that other workers of this host vouch for.
    ``counted`` is told how many events the file has once nobody else sends any.
    Meanwhile nobody opens the file: raises :class:`SessionLockedError` when somebody
    has it open. A deletion of the session, or of one resumed with it, ends this: 409.
    """
    saved_id = normalize_session_stem(path)
    known = await asyncio.to_thread(lambda: known_of(path, read_session_meta(path)))
    defaults = await asyncio.to_thread(guard_defaults)
    async with held_off_loop(path):
        sending = _push(
            host,
            request,
            path,
            on_node,
            saved_id,
            mirror,
            bring,
            {
                "pwd_override": pwd_override,
                "workspace_overrides": workspace_overrides,
                "missing_images": "error",
                "image_repair_confirmation": image_repair_confirmation,
                "graph_id": saved_id,
                "taken_ids": sorted(taken_ids),
                "closed_members": sorted(closed_members),
                "models": list(models),
                "cut": dict(cut or {}),
                "goes_on": goes_on,
                "use_all_parts": known.whole,
                "known_parts": sorted({*known.fingerprints, *known_parts}),
                "guard_defaults": defaults,
            },
            member_id,
            counted,
        )
        try:
            return await giving_way(sending)
        except GaveWayError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc


async def _push(
    host: Any,
    request: Any,
    path: Path,
    on_node: str,
    saved_id: str,
    mirror: SessionMirrorWriter | None,
    bring: Callable[[], Awaitable[None]] | None,
    options: dict[str, Any],
    member_id: str | None,
    counted: Callable[[dict[str, int] | None], None] | None,
) -> tuple[str, dict, bool | None, str, list[dict[str, Any]]]:
    """Send the held file and have the worker adopt it with ``options``."""
    version = getattr(host, "lab_version_of", lambda _node: "")(on_node)
    if version and not host_can_serve(SEGMENTED_SESSIONS_SINCE, version):
        raise HTTPException(status_code=409, detail=too_old(on_node))
    if mirror is not None:
        mirror.continue_in(saved_id, path)
        mirror.hand_over(saved_id, on_node, by=request)
    if counted is not None:
        counted(await asyncio.to_thread(saved_event_ends, path))

    resume_token = uuid4().hex
    rel = staged_path(resume_token, path.name)
    worker_path = ""
    transferred = False
    resumed_sid = ""
    try:
        await _send_file(host, on_node, rel, path)
        transferred = True
        await _send_drives(host, on_node, rel, path)
        if bring is not None:
            await bring()
        send_large = await send_artifacts(host, on_node, rel, path)
        target_path_resp = await host.request(
            to_node=on_node,
            namespace="terrarium.files",
            type="stat",
            body={"scope": "config://", "path": rel},
            timeout=10.0,
        )
        if isinstance(target_path_resp, dict) and "error" in target_path_resp:
            error = target_path_resp["error"]
            message = error.get("message", "") if isinstance(error, dict) else ""
            raise HTTPException(
                status_code=502,
                detail=f"worker {on_node!r} failed to receive .kohakutr: {message}",
            )
        stat = (
            target_path_resp.get("stat") if isinstance(target_path_resp, dict) else None
        )
        reported_path = stat.get("path") if isinstance(stat, dict) else None
        if not isinstance(reported_path, str) or not reported_path:
            raise HTTPException(
                status_code=502,
                detail=(
                    f"worker {on_node!r} did not report the scoped absolute "
                    "path of the transferred session"
                ),
            )
        worker_path = reported_path

        verb, resume_body = addressed(
            on_node,
            "resume",
            {
                "scope": "config://",
                "rel": rel,
                # Older workers consume the absolute path while updated workers
                # resolve scope+rel against their own config root.
                "path": worker_path,
                "resume_token": resume_token,
                **options,
            },
        )
        worker_response = await _resume_on_worker(host, on_node, verb, resume_body)
        if not isinstance(worker_response, dict):
            raise HTTPException(
                status_code=502,
                detail=f"worker {on_node!r} returned an invalid resume response",
            )
        image_report = worker_response.get("missing_resume_images")
        if isinstance(image_report, dict):
            raise HTTPException(
                status_code=409,
                detail={**image_report, "node": on_node, "member_id": member_id},
            )
        if "error" in worker_response:
            error = worker_response["error"]
            kind = error.get("kind") if isinstance(error, dict) else None
            status = 400 if kind in ("invalid", "not_found") else 502
            message = error.get("message", "") if isinstance(error, dict) else ""
            busy = isinstance(error, dict) and error.get("busy") is True
            raise HTTPException(
                status_code=status,
                detail=f"worker {on_node!r} resume failed: {message}",
            ) from (WorkerBusyError(message) if busy else None)
        sid = worker_response.get("session_id", "")
        if not isinstance(sid, str) or not sid:
            raise HTTPException(
                status_code=502,
                detail=f"worker {on_node!r} returned no session_id",
            )
        resumed_sid = sid
        meta = worker_response.get("meta", {}) or {}
        if not isinstance(meta, dict):
            raise HTTPException(
                status_code=502,
                detail=f"worker {on_node!r} returned invalid session metadata",
            )
        raw_creatures = worker_response.get("creatures", [])
        if not isinstance(raw_creatures, list):
            raise HTTPException(
                status_code=502,
                detail=f"worker {on_node!r} returned an invalid creature roster",
            )
        worker_creatures: list[dict[str, Any]] = []
        for item in raw_creatures:
            if not isinstance(item, dict):
                raise HTTPException(
                    status_code=502,
                    detail=f"worker {on_node!r} returned an invalid creature roster",
                )
            creature_id = item.get("creature_id")
            if not isinstance(creature_id, str) or not creature_id:
                raise HTTPException(
                    status_code=502,
                    detail=f"worker {on_node!r} returned a creature without an id",
                )
            worker_creatures.append(
                {
                    "creature_id": creature_id,
                    "name": str(item.get("name") or creature_id),
                    "running": bool(item.get("running", True)),
                    "is_privileged": bool(item.get("is_privileged", False)),
                }
            )
    except BaseException as exc:
        if resumed_sid:
            try:
                await host.request(
                    to_node=on_node,
                    namespace="terrarium.session",
                    type="rollback_resume",
                    body={"graph_id": resumed_sid},
                    timeout=60.0,
                )
            except Exception:
                pass
        elif transferred and worker_path:
            try:
                cleanup = await host.request(
                    to_node=on_node,
                    namespace="terrarium.session",
                    type="rollback_resume",
                    body={
                        "session_path": worker_path,
                        "resume_token": resume_token,
                    },
                    timeout=30.0,
                )
                if not isinstance(cleanup, dict) or cleanup.get("ok") is not True:
                    raise RuntimeError("worker did not confirm deletion")
            except Exception as cleanup_error:
                if isinstance(exc, HTTPException) and exc.status_code == 409:
                    raise HTTPException(
                        status_code=502,
                        detail=f"worker {on_node!r} could not clean up the staged resume",
                    ) from cleanup_error
        elif transferred:
            try:
                await host.request(
                    to_node=on_node,
                    namespace="terrarium.files",
                    type="delete",
                    body={"scope": "config://", "path": str(PurePosixPath(rel).parent)},
                    timeout=30.0,
                )
            except Exception:
                pass
        if isinstance(exc, asyncio.CancelledError):
            raise
        if isinstance(exc, FileTransferSourceError):
            raise HTTPException(status_code=404, detail=error_text(exc)) from exc
        if isinstance(exc, HTTPException):
            raise
        if not isinstance(exc, Exception):
            raise
        if (said := told(exc)) is not None:
            raise said from exc
        raise HTTPException(
            status_code=502, detail=f"lab transport error: {error_text(exc)}"
        ) from exc

    worker_pwd_exists = worker_response.get("pwd_exists")
    if not isinstance(worker_pwd_exists, bool):
        worker_pwd_exists = None
    send_large()
    remote_session_path = str(worker_response.get("session_path") or worker_path)
    return sid, meta, worker_pwd_exists, remote_session_path, worker_creatures


__all__ = ["push_and_resume_member"]
