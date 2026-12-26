"""Expose a worker's live session stores through ``terrarium.session``.

The adapter supports history, store discovery, and adoption of a
``.kohakutr`` file that the controller has already copied to the worker.
"""

import asyncio
import os
import shutil
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError, error_text
from kohakuterrarium.laboratory._internal.app.app import AppMessage
from kohakuterrarium.machines.answers.file_scopes import resolve_in_scope
from kohakuterrarium.machines.passing import may_pass
from kohakuterrarium.laboratory.protocols import LabRegistrar
from kohakuterrarium.session.files import same_session, session_key
from kohakuterrarium.session.last_run import ended_with, leave_open_turns
from kohakuterrarium.session.occupancy.family import acquire_family
from kohakuterrarium.session.occupancy.mutation import (
    await_mutation,
    run_admitted_mutation,
)
from kohakuterrarium.session.readonly.ends import has_more_than
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.resume.images import MissingResumeImagesError
from kohakuterrarium.session.resume.staged import STAGING_FOLDER
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.fork import new_child_id
from kohakuterrarium.session.store.identity import new_conversation_id
from kohakuterrarium.session.store.owners import add_owners
from kohakuterrarium.session.machines.unanswered import note_unanswered
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    left_in_order,
    read_killed_jobs,
    read_last_words,
    read_restart,
    read_run_classes,
    read_unread_mail,
    read_waiting_inputs,
)
from kohakuterrarium.studio.sessions.stop import marks
from kohakuterrarium.terrarium.drive.store.migration import drive_sidecar_family
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY, parse_manifest
from kohakuterrarium.terrarium.session.observers import announce_change
from kohakuterrarium.terrarium.session.shown_name import name_in_meta
from kohakuterrarium.terrarium.session.unload import unload_session_graph
from kohakuterrarium.terrarium.resume.workspace import (
    preflight_session_workspaces,
    WorkspaceResumeError,
    plan_workspace_resume,
    preflight_to_dict,
    preflight_workspace_resume,
)
from kohakuterrarium.terrarium.service.limited import received
from kohakuterrarium.terrarium.service.node.jobs import jobs_of
from kohakuterrarium.terrarium.service.node.registry import NodeOperation
from kohakuterrarium.terrarium.guest.seat import seat_who_asks
from kohakuterrarium.utils.file.path import real_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import progress_sink

logger = get_logger(__name__)

_RESUME_TOKEN_TTL_SECONDS = 300.0
_MAX_RESUME_TOKENS = 256


def _transfer_path(engine: Terrarium, raw_path: object) -> Path:
    """Resolve a controller-uploaded session path within config/resume."""
    if not isinstance(raw_path, str) or not raw_path:
        raise ValueError("session_path is required")
    path = real_path(Path(raw_path).expanduser())
    transfer_root = resolve_in_scope("config://", STAGING_FOLDER, engine)
    try:
        path.relative_to(transfer_root)
    except ValueError as exc:
        raise ValueError(
            "session_path must be inside the config resume transfer directory"
        ) from exc
    if path.suffix != ".kohakutr":
        raise ValueError("session_path must identify a .kohakutr transfer")
    return path


def _transfer_family(path: Path) -> list[Path]:
    """Explicit SQLite family for a transferred ``.kohakutr`` file and its Drives."""
    drives = map(Path, drive_sidecar_family(path))
    return [path, Path(f"{path}-wal"), Path(f"{path}-shm"), *drives]


def _last_run(
    copy: Path, ran_in: Path | None, cut: dict[str, Any] | None
) -> dict[str, Any]:
    """What the creatures of ``copy`` were doing when its session last ran.

    ``ran_in`` is the file it ran in when this program ended: its unfinished jobs ended
    with it. Nothing when that cannot be read. Requires blocking.
    """
    try:
        if cut:
            leave_open_turns(copy)
        found = {
            "classes": read_run_classes(copy),
            "inputs": read_waiting_inputs(copy),
            "mail": read_unread_mail(copy),
            "words": read_last_words(copy),
        }
        if ran_in is not None and ended_with(copy, ran_in):
            found["jobs"] = read_killed_jobs(copy)
            found["restart"] = read_restart(copy)
        return found
    except Exception as exc:  # noqa: BLE001 - the session resumes without it
        logger.warning("last run of a session unreadable", error=str(exc))
        return {"classes": {}}


def _closed_in_order(ran_in: Path | None) -> bool:
    """Whether this program closed the session of the file ``ran_in`` when it was told to
    end; not when that cannot be told. Requires blocking."""
    try:
        return ran_in is not None and left_in_order(current_file(ran_in))
    except Exception as exc:  # noqa: BLE001 - its turns then wait for the user
        logger.warning("the end of a session is not known", error=str(exc))
        return False


def _remove_staging(engine: Terrarium, path: Path) -> None:
    """Remove the folder made for the copy at ``path``, with its artifacts."""
    root = resolve_in_scope("config://", STAGING_FOLDER, engine)
    if path.parent.parent == root:
        shutil.rmtree(path.parent, ignore_errors=True)


def _unlink_transfer_family(path: Path) -> None:
    """Occupy the transfer family, then unlink every explicit member."""
    family = _transfer_family(path)
    lease = acquire_family(family, "delete_transfer")
    try:
        for candidate in family:
            candidate.unlink(missing_ok=True)
    finally:
        lease.finish(source_released=True)


class TerrariumSessionAdapter:
    """Worker-side ``terrarium.session`` APP extension.

    ``session_attacher`` mirrors the engine's sessions to the controller.
    ``prepare_model`` gets what a model selector needs before a resume builds it,
    ``prepare_shared_models`` what the default model and compactions need.
    """

    NAMESPACE = "terrarium.session"

    def __init__(
        self,
        engine: Terrarium,
        lab_node: LabRegistrar,
        *,
        session_attacher: Any = None,
        prepare_model: Callable[[str], Awaitable[None]] | None = None,
        prepare_shared_models: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self._engine = engine
        self._prepare_model = prepare_model
        self._prepare_shared_models = prepare_shared_models
        self._session_attacher = session_attacher
        self._node = lab_node
        self._resume_tokens: dict[str, tuple[str, str, float]] = {}
        # Resume token → job, while the job runs.
        self._resuming: dict[str, str] = {}
        # The session ids that are being adopted.
        self._adopting: set[str] = set()
        lab_node.register_app_extension(self.NAMESPACE, self._dispatch)
        logger.info("lab adapter registered", namespace=self.NAMESPACE)

    def detach(self) -> None:
        self._node.unregister_app_extension(self.NAMESPACE)
        logger.info("lab adapter detached", namespace=self.NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        return await self._answered(msg.type, self._received(msg))

    async def _received(self, msg: AppMessage) -> dict[str, Any]:
        with received(msg.type, msg.body or {}) as type_:
            return await self._handle(replace(msg, type=type_))

    async def _answered(
        self, what: str, work: Awaitable[dict[str, Any]]
    ) -> dict[str, Any]:
        """What ``work`` answers; an error it raises is an answer too."""
        try:
            return await work
        except KeyError as e:
            return {"error": {"kind": "not_found", "message": error_text(e)}}
        except ValueError as e:
            return {"error": {"kind": "invalid", "message": str(e)}}
        except Exception as e:
            passes = may_pass(e)
            if passes:
                logger.warning("not done now", what=what, error=error_text(e))
            else:
                logger.exception("terrarium.session handler failed: %s", what)
            message = error_text(e)
            return {"error": {"kind": "session", "message": message, "busy": passes}}

    async def _handle(self, msg: AppMessage) -> dict[str, Any]:
        match msg.type:
            case "history":
                return self._op_history(msg.body)
            case "stores":
                return self._op_stores(msg.body)
            case "workspace_preflight":
                return self._op_workspace_preflight(msg.body)
            case "resume":
                return await self._op_resume(msg.body)
            case "set_lifecycle":
                return self._op_set_lifecycle(msg.body)
            case "add_owner":
                return self._op_add_owner(msg.body)
            case "unload":
                return await self._op_unload(msg.body)
            case "set_aside":
                return await self._op_set_aside(msg.body)
            case "rollback_resume":
                return await self._op_rollback_resume(msg.body)
            case "delete_transfer":
                return await self._dispatch_delete_transfer(msg.body)
            case _:
                return {
                    "error": {
                        "kind": "unknown_type",
                        "message": f"unsupported terrarium.session type: {msg.type!r}",
                    }
                }

    def _op_history(self, body: dict[str, Any]) -> dict[str, Any]:
        session_id = body.get("session_id")
        agent = body.get("agent")
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("session_id is required")
        if not isinstance(agent, str) or not agent:
            raise ValueError("agent is required")
        store = self._resolve_store(session_id)
        events = store.get_events(agent)
        since = body.get("since")
        if isinstance(since, int):
            events = [e for e in events if int(e.get("event_id", 0)) > since]
        limit = body.get("limit")
        if isinstance(limit, int) and limit > 0:
            events = events[:limit]
        return {"events": events}

    def _op_stores(self, body: dict[str, Any]) -> dict[str, Any]:
        # Only attached stores are authoritative for sessions owned by this worker.
        stores = getattr(self._engine, "_session_stores", {}) or {}
        session_id = str(body.get("session_id") or "")
        details = []
        for graph_id, store in stores.items():
            if session_id and session_id not in {str(graph_id), str(store.session_id)}:
                continue
            details.append(
                {
                    "session_id": str(graph_id),
                    "path": str(store.path),
                    "conversation_id": str(store.meta.get("conversation_id") or ""),
                }
            )
        result: dict[str, Any] = {"session_ids": sorted(stores.keys())}
        if session_id:
            result["stores"] = details
        return result

    def _op_set_lifecycle(self, body: dict[str, Any]) -> dict[str, Any]:
        path = current_file(str(body.get("session_path") or body.get("path") or ""))
        if not path.is_file():
            raise ValueError("set_lifecycle requires an existing session_path")
        is_open = bool(body.get("conversation_open"))
        status = str(body.get("status") or ("running" if is_open else "completed"))
        stores = getattr(self._engine, "_session_stores", {}) or {}
        store = next(
            (item for item in stores.values() if same_session(item.path, path)),
            None,
        )
        owns_store = store is None
        if store is None:
            store = SessionStore(path)
        try:
            store.set_conversation_open(is_open)
            store.update_status(status)
            store.checkpoint()
        finally:
            if owns_store:
                store.close(update_status=False)
        return {"ok": True, "session_path": str(path)}

    def _op_add_owner(self, body: dict[str, Any]) -> dict[str, Any]:
        """Record who started a live session; the controller's mirror follows."""
        session_id = str(body.get("session_id") or "")
        owner = str(body.get("owner") or "")
        if not session_id or not owner:
            raise ValueError("session_id and owner are required")
        owners = add_owners(self._resolve_store(session_id), [owner])
        announce_change(self._engine, session_id)
        return {"ok": True, "owners": owners}

    async def _op_unload(self, body: dict[str, Any]) -> dict[str, Any]:
        graph_id = str(body.get("graph_id") or "")
        if not graph_id:
            raise ValueError("unload requires graph_id")
        path = body.get("session_path")
        ended = await self._engine.arrivals.end_in(graph_id)
        if ended and graph_id not in self._engine._topology.graphs:
            # It had only begun to start or to resume.
            self._forget_graph_tokens(graph_id)
            if path:
                await asyncio.to_thread(marks.note_stopped, [Path(path)])
            return {"ok": True, "removed": [], "ran": False}
        store = self._engine._session_stores.get(graph_id)
        if store is None and graph_id not in self._engine._topology.graphs:
            # A previous successful unload may have lost its reply. Only the
            # matching saved graph can establish that this retry is complete.
            if not path or not Path(path).is_file():
                raise ValueError("unload retry requires the saved session_path")
            if any(
                session_key(item.path) == session_key(path)
                for item in self._engine._session_stores.values()
            ):
                raise ValueError("session is attached to a different graph")
            manifest = parse_manifest(read_session_meta(path).get(MANIFEST_KEY))
            if manifest.graph_id != graph_id:
                raise ValueError("session_path does not match the saved graph")
            await asyncio.to_thread(marks.note_stopped, [Path(path)])
            return {
                "ok": True,
                "removed": sorted(c.creature_id for c in manifest.creatures),
                "ran": False,
            }
        if path and (store is None or session_key(store.path) != session_key(path)):
            raise ValueError("session_path does not match the live graph")
        removed = await unload_session_graph(self._engine, graph_id)
        if self._session_attacher is not None:
            self._session_attacher.end_graph(graph_id)
        if store is not None:
            store.close(update_status=False)
        self._forget_graph_tokens(graph_id)
        return {"ok": True, "removed": list(removed)}

    async def _op_set_aside(self, body: dict[str, Any]) -> dict[str, Any]:
        """Stop a session that was resumed on another worker, named ``resumed_on``.

        ``known`` counts the events that worker started with. What this copy has
        beyond them becomes a saved session of its own, kept from ``label``. ``title``
        is what the user calls the session. A host that asks with ``as_part`` gets it as
        a part of the session instead, once it answers what it wants of an ended one.
        One that does not run here any more is done with.
        """
        graph_id = str(body.get("graph_id") or "")
        if graph_id not in self._engine._topology.graphs:
            return {"ok": True, "saved_as": None}
        store = self._engine._session_stores.get(graph_id)
        logger.warning(
            "stopping session %s here: the user resumed it on machine %s",
            graph_id,
            body.get("resumed_on") or "another one",
        )
        await self._op_unload({"graph_id": graph_id})
        if store is None or self._session_attacher is None or body.get("as_part"):
            return {"ok": True, "saved_as": None}
        known = body.get("known")
        if known is not None and not await asyncio.to_thread(
            has_more_than, store.path, known
        ):
            return {"ok": True, "saved_as": None}
        meta = await asyncio.to_thread(read_session_meta, store.path)
        copy_id = new_child_id(graph_id)
        now = datetime.now(timezone.utc).isoformat()
        name = body.get("title") or name_in_meta(meta, graph_id)
        label = body.get("label") or "copy"
        changes = {
            "session_id": copy_id,
            "conversation_id": new_conversation_id(),
            "name": f"{name} ({label})",
            "status": "paused",
            "conversation_open": False,
            "lineage": {
                **(meta.get("lineage") or {}),
                "fork": {
                    "parent_session_id": graph_id,
                    "fork_point": None,
                    "fork_created_at": now,
                    "kept_from": label,
                },
            },
        }
        await self._session_attacher.send_copy(store.path, copy_id, changes)
        return {"ok": True, "saved_as": copy_id}

    def _reject_active_transfer(self, path: Path) -> None:
        stores = getattr(self._engine, "_session_stores", {}) or {}
        if any(
            session_key(store.path) == session_key(path) for store in stores.values()
        ):
            raise ValueError("delete_transfer refuses an active session store")

    def _op_delete_transfer(self, body: dict[str, Any]) -> dict[str, Any]:
        path = _transfer_path(self._engine, body.get("session_path"))
        self._reject_active_transfer(path)
        _unlink_transfer_family(path)
        _remove_staging(self._engine, path)
        return {"ok": True, "session_path": str(path)}

    async def _dispatch_delete_transfer(self, body: dict[str, Any]) -> dict[str, Any]:
        path = _transfer_path(self._engine, body.get("session_path"))
        self._reject_active_transfer(path)
        await self._delete_inactive_family(path)
        return {"ok": True, "session_path": str(path)}

    async def _delete_inactive_family(self, path: Path) -> None:
        family = _transfer_family(path)

        def mutate():
            self._reject_active_transfer(path)
            for candidate in family:
                candidate.unlink(missing_ok=True)
            _remove_staging(self._engine, path)

        await run_admitted_mutation(
            lambda: acquire_family(family, "delete_transfer"), mutate
        )

    def _remember_resume_token(self, token: str, graph_id: str, path: Path) -> None:
        now = time.monotonic()
        self._resume_tokens = {
            key: value for key, value in self._resume_tokens.items() if value[2] > now
        }
        while len(self._resume_tokens) >= _MAX_RESUME_TOKENS:
            self._resume_tokens.pop(next(iter(self._resume_tokens)))
        self._resume_tokens[token] = (
            graph_id,
            session_key(path),
            now + _RESUME_TOKEN_TTL_SECONDS,
        )

    def _resolve_resume_token(self, token: str, path: Path) -> str:
        claim = self._resume_tokens.get(token)
        if claim is None or claim[2] <= time.monotonic():
            self._resume_tokens.pop(token, None)
            return ""
        if claim[1] != session_key(path):
            raise ValueError("resume_token does not match session_path")
        return claim[0]

    def _forget_graph_tokens(self, graph_id: str) -> None:
        for token, claim in list(self._resume_tokens.items()):
            if claim[0] == graph_id:
                self._resume_tokens.pop(token, None)

    async def _op_rollback_resume(self, body: dict[str, Any]) -> dict[str, Any]:
        graph_id = str(body.get("graph_id") or "")
        requested_path = str(body.get("session_path") or "")
        if not graph_id and not requested_path:
            raise ValueError("rollback_resume requires graph_id or session_path")
        stores = getattr(self._engine, "_session_stores", {}) or {}
        if not graph_id:
            token = body.get("resume_token")
            if not isinstance(token, str) or not token:
                raise ValueError("path rollback requires resume_token")
            transfer_path = _transfer_path(self._engine, requested_path)
            requested_path = str(transfer_path)
            if token in self._resuming:
                await jobs_of(self._engine).cancel(self._resuming[token])
            graph_id = self._resolve_resume_token(token, transfer_path)
            if not graph_id:
                return await self._dispatch_delete_transfer(
                    {"session_path": requested_path}
                )
        if self._session_attacher is not None:
            # The controller restores its own copy of an undone resume.
            await self._session_attacher.undo_graph(graph_id)
        store = stores.get(graph_id)
        session_path = (
            Path(store.path)
            if store is not None
            else (Path(requested_path) if requested_path else None)
        )
        if store is not None and stores.get(graph_id) is store:
            # Detach before removals so topology changes cannot split the
            # just-adopted store into fresh persisted sessions.
            stores.pop(graph_id, None)
            owned_sessions = getattr(self._engine, "_owned_sessions", None)
            if isinstance(owned_sessions, set):
                owned_sessions.discard(graph_id)
        creature_ids = [
            creature.creature_id
            for creature in self._engine.list_creatures()
            if creature.graph_id == graph_id
        ]
        for creature_id in reversed(creature_ids):
            await self._engine.remove_creature(creature_id)
        if store is not None:
            try:
                store.close(update_status=False)
            except Exception:
                pass
        self._forget_graph_tokens(graph_id)
        if session_path is not None:
            cleanup = asyncio.create_task(self._delete_inactive_family(session_path))
            await await_mutation(cleanup)
        return {"ok": True, "removed": creature_ids}

    def _op_workspace_preflight(self, body: dict[str, Any]) -> dict[str, Any]:
        """Validate saved paths on the worker without creating a runtime."""
        raw_manifest = body.get("manifest")
        if raw_manifest is not None:
            manifest = parse_manifest(raw_manifest)
            replacements = body.get("workspace_overrides")
            pwd_override = body.get("pwd_override")
            if pwd_override is not None and replacements:
                raise ValueError(
                    "pwd_override and workspace_overrides are mutually exclusive"
                )
            if pwd_override is not None:
                replacements = {
                    item.creature_id: pwd_override for item in manifest.creatures
                }
            closed = body.get("closed_members") or ()
            unread = body.get("unread") or ()
            if not replacements:
                preflight = preflight_workspace_resume(manifest, closed, unread)
                return {"legacy": False, **preflight_to_dict(preflight)}
            try:
                plan = plan_workspace_resume(
                    manifest,
                    replacements,
                    allow_valid_targets=pwd_override is not None,
                    closed_members=closed,
                    unread=unread,
                )
            except WorkspaceResumeError as exc:
                return {
                    "legacy": False,
                    "ready": False,
                    "members": [],
                    "gaps": [],
                    "error": {"code": exc.code.value, "message": str(exc)},
                }
            preflight = preflight_workspace_resume(plan.manifest, unread=unread)
            return {"legacy": False, **preflight_to_dict(preflight)}
        saved_pwd = body.get("legacy_pwd")
        if "legacy_pwd" in body:
            effective_pwd = body.get("pwd_override") or saved_pwd
            has_pwd = isinstance(effective_pwd, str) and bool(effective_pwd.strip())
            ready = has_pwd and Path(effective_pwd).is_dir()
            return {
                "legacy": True,
                "ready": ready,
                "members": [],
                "gaps": (
                    []
                    if ready
                    else [
                        {
                            "gap_id": "legacy",
                            "saved_pwd": (
                                effective_pwd if isinstance(effective_pwd, str) else ""
                            ),
                            "status": "invalid",
                            "creature_ids": [],
                        }
                    ]
                ),
            }
        path = body.get("path")
        if not isinstance(path, str) or not path:
            raise ValueError("path, manifest, or legacy_pwd is required")
        local = Path(path)
        if not local.exists():
            raise FileNotFoundError(f"no .kohakutr at {path!r}")
        preflight = preflight_session_workspaces(local)
        if preflight is None:
            return {"legacy": True, "ready": True, "members": [], "gaps": []}
        return {"legacy": False, **preflight_to_dict(preflight)}

    async def _op_remove(self, body: dict[str, Any]) -> dict[str, Any]:
        raise ValueError("remove is unsupported; use rollback_resume")

    async def _op_resume(self, body: dict[str, Any]) -> dict[str, Any]:
        """Adopt a session file already present on the worker.

        With ``as_job`` the answer is the job that does it, and the result of the job
        is what this would have answered.
        """
        scope = body.get("scope")
        rel = body.get("rel")
        if isinstance(scope, str) and scope:
            if not isinstance(rel, str) or not rel:
                raise ValueError("rel is required with scope")
            local = resolve_in_scope(scope, rel, self._engine)
        else:
            path = body.get("path")
            if not isinstance(path, str) or not path:
                raise ValueError("path or scope+rel is required")
            local = Path(path)
        resume_token = body.get("resume_token")
        if resume_token is not None and (
            not isinstance(resume_token, str)
            or not resume_token
            or len(resume_token) > 128
        ):
            raise ValueError(
                "resume_token must be a non-empty string of at most 128 chars"
            )
        workspace_overrides = body.get("workspace_overrides")
        if body.get("pwd_override") is not None and workspace_overrides:
            raise ValueError(
                "pwd_override and workspace_overrides are mutually exclusive"
            )
        # The controller mirrors the graph's events into the file of this name.
        graph_id = body.get("graph_id")
        if graph_id is not None and not isinstance(graph_id, str):
            raise ValueError("graph_id must be a string")
        if not local.exists():
            raise FileNotFoundError(f"no .kohakutr at {str(local)!r}")
        if not body.get("as_job"):
            return await self._adopt(local, body)
        job = jobs_of(self._engine).start(self, _RESUME, {"local": local, "body": body})
        if resume_token is not None:
            self._resuming[resume_token] = job.job_id
        return {"job": job.snapshot()}

    @contextmanager
    def _only_one(self, graph_id: str | None) -> Iterator[None]:
        """Refuse a session that runs here already: a second copy would part from it."""
        if graph_id is None:
            yield
            return
        if graph_id in self._engine._topology.graphs or graph_id in self._adopting:
            raise ConflictError(f"Session {graph_id} runs on this machine already")
        self._adopting.add(graph_id)
        try:
            yield
        finally:
            self._adopting.discard(graph_id)

    async def _adopt(self, local: Path, body: dict[str, Any]) -> dict[str, Any]:
        """Run the session of ``local`` here, as ``body`` asks for it.

        Each creature is put back to what it was doing. What ended with this program goes
        on by itself with ``goes_on``, but not after a crash; else when the user says so.
        What was typed and waited behind it is sent with ``goes_on`` in both cases.
        """
        if self._prepare_model is not None:
            for selector in dict.fromkeys(body.get("models") or ()):
                await self._prepare_model(selector)
        if self._prepare_shared_models is not None:
            await self._prepare_shared_models()
        attacher, cut = self._session_attacher, body.get("cut")
        ran_in = attacher.left_in(body.get("graph_id")) if attacher else None
        left = await asyncio.to_thread(_last_run, local, ran_in, cut)
        in_order = await asyncio.to_thread(_closed_in_order, ran_in)
        ids = self._engine._recipe_identities
        try:
            with (
                self._only_one(body.get("graph_id")),
                ids.avoiding(body.get("taken_ids", [])),
            ):
                sid = await self._engine.adopt_session(
                    local,
                    pwd=body.get("pwd_override"),
                    workspace_overrides=body.get("workspace_overrides"),
                    llm=body.get("llm"),
                    missing_images=body.get("missing_images", "warn"),
                    image_repair_confirmation=body.get("image_repair_confirmation"),
                    graph_id=body.get("graph_id"),
                    closed_members=body.get("closed_members") or (),
                    use_all_parts=bool(body.get("use_all_parts")),
                    known_parts=body.get("known_parts") or (),
                    guard_defaults=body.get("guard_defaults"),
                    io="hosted",
                )
        except MissingResumeImagesError as exc:
            return {"missing_resume_images": exc.report.detail()}
        resume_token = body.get("resume_token")
        if resume_token is not None:
            self._remember_resume_token(resume_token, sid, local)
        store = getattr(self._engine, "_session_stores", {}).get(sid)
        if store is not None and cut:
            note_unanswered(store, machine=cut["machine"], waits=cut["waits"])
        goes_on = bool(body.get("goes_on")) and "jobs" in left
        await apply_run_classes(
            self._engine,
            sid,
            **left,
            unexpected="restart" in left and not in_order,
            nudge=goes_on and in_order,
            send_inputs=goes_on,
        )
        meta = store.load_meta() if store is not None else {}
        creatures = [
            {
                "creature_id": str(creature.creature_id),
                "name": str(getattr(creature, "name", creature.creature_id)),
                "running": bool(getattr(creature, "is_running", True)),
                "is_privileged": bool(getattr(creature, "is_privileged", False)),
            }
            for creature in self._engine.list_creatures()
            if getattr(creature, "graph_id", None) == sid
        ]
        await seat_who_asks(self._engine, sid)
        # Path validity must be evaluated here; the controller cannot stat the
        # worker's filesystem.
        saved_pwd = str(meta.get("pwd", "") or "")
        return {
            "session_id": sid,
            "session_path": str(local),
            "meta": dict(meta),
            "creatures": creatures,
            "pwd_exists": (not saved_pwd) or os.path.isdir(saved_pwd),
        }

    def _resolve_store(self, session_id: str) -> SessionStore:
        stores = getattr(self._engine, "_session_stores", {}) or {}
        store = stores.get(session_id)
        if store is None:
            raise KeyError(f"no live session store for {session_id!r}")
        return store


async def _resume_job(
    adapter: TerrariumSessionAdapter,
    *,
    progress: Callable[..., None],
    local: Path,
    body: dict[str, Any],
) -> dict[str, Any]:
    def report(phase: str, done: int | None, total: int | None) -> None:
        progress(phase=phase, done=done, total=total)

    try:
        with progress_sink(report):
            return await adapter._answered("resume", adapter._adopt(local, body))
    finally:
        adapter._resuming.pop(body.get("resume_token"), None)


_RESUME = NodeOperation("sessions.resume", _resume_job, job=True)

__all__ = ["TerrariumSessionAdapter"]
