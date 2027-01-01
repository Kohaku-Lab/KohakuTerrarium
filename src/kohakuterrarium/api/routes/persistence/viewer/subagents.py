"""Read-only persisted sub-agent conversation endpoints."""

import asyncio
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved_parts import (
    whole_or_404,
    read_part,
    read_whole,
)
from kohakuterrarium.api.routes.persistence.viewer.viewer import session_view
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConflictError, InvalidRequestError, NotFoundError
from kohakuterrarium.studio.persistence.live import Elsewhere, written_elsewhere
from kohakuterrarium.studio.persistence.teams.teams import in_removed
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

read_view = deferred("kohakuterrarium.studio.persistence.viewer.views:read_view")

router = Router()


@router.get("/{session_name}/subagents")
async def get_session_subagents(
    session_name: str,
    parent: str | None = None,
    name: str | None = None,
    job_id: str | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """List persisted sub-agent runs in one session or cluster."""

    def merge(parts: list[tuple[str, Any]]) -> dict[str, Any]:
        runs = [
            {**row, "member_sid": member_sid}
            for member_sid, payload in parts
            for row in payload["runs"]
        ]
        return {"session_name": session_name, "runs": runs}

    return await session_view(
        service,
        folders,
        session_name,
        "subagent_runs",
        {"parent": parent, "name": name, "job_id": job_id},
        merge=merge,
    )


class _NotSentError(NotFoundError):
    """The machine that has the conversation is away with it."""


async def _of_machine(
    service: TerrariumService,
    there: Elsewhere,
    asked: dict[str, Any],
    read: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    """A conversation of a session that another machine writes.

    The copy here gets it last, and a machine that resumed the session was not given
    it: what the one lacks is asked of the other.
    """
    found, failed = None, None
    if there.connected:
        try:
            found = await there.ask(service, "sessions.view", **asked)
        except Exception as exc:  # noqa: BLE001 - raised when the copy lacks it too
            failed = exc
        if found is not None and found["messages"]:
            return found
    try:
        return await asyncio.to_thread(read)
    except NotFoundError:
        if found is not None:
            return found
        if failed is not None:
            raise failed
        raise _NotSentError(
            f"machine {there.node!r} is not connected and has not sent"
            " this conversation yet"
        ) from None


@router.get("/{session_name}/subagents/conversation")
async def get_session_subagent_conversation(
    session_name: str,
    parent: str,
    job_id: str | None = None,
    name: str | None = None,
    run: int | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Read an exact persisted conversation with safe legacy fallback."""
    view = "subagent_conversation"
    args = {"parent": parent, "job_id": job_id, "name": name, "run": run}
    parts = await whole_or_404(session_name, service, folders)
    own = parent.partition(":")[0]
    parts = [
        part
        for part in parts
        if part.path is not None
        and (not part.removed or own in part.creatures or "@" in own)
    ]
    if (one := in_removed(parent, parts)) is not None:
        part, own = one
        parts, args = [part], {**args, "parent": own}
        session_name = part.name
    members = [(part.name, part.path) for part in parts]

    async def ask(name: str, path: Path) -> dict[str, Any]:
        read = partial(read_view, path, view, args)
        asked = {"view": view, "args": args}
        if (there := written_elsewhere(service, path)) is None:
            return await read_part(service, name, "sessions.view", asked, path, read)
        whole = partial(read_whole, [path], read)
        found = await _of_machine(service, there, asked, whole)
        return {**found, "session_name": name}

    try:
        if len(members) == 1:
            return await ask(session_name, members[0][1])
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except InvalidRequestError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc

    async def _build_cluster() -> list[tuple[str, dict[str, Any]]]:
        resolved: list[tuple[str, dict[str, Any]]] = []
        conflicts: list[ConflictError] = []
        invalid: list[InvalidRequestError] = []
        untold: list[Exception] = []
        for member_sid, path in members:
            try:
                resolved.append((member_sid, await ask(member_sid, path)))
            except _NotSentError as exc:
                untold.append(exc)
            except NotFoundError:
                continue
            except ConflictError as exc:
                conflicts.append(exc)
            except InvalidRequestError as exc:
                invalid.append(exc)
            except Exception as exc:  # noqa: BLE001 - raised when no part has it
                untold.append(exc)
        exact = [
            entry for entry in resolved if entry[1].get("resolution") == "exact_job_id"
        ]
        if exact:
            duplicate_exact = [
                conflict
                for conflict in conflicts
                if "multiple persisted runs match job_id" in str(conflict)
            ]
            if duplicate_exact:
                raise duplicate_exact[0]
            return exact
        if conflicts:
            raise conflicts[0]
        if resolved:
            return resolved
        if invalid:
            raise invalid[0]
        if untold:
            raise untold[0]
        return []

    try:
        per_member = await _build_cluster()
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except InvalidRequestError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    if not per_member:
        raise HTTPException(404, "sub-agent conversation not found")
    exact = [
        entry for entry in per_member if entry[1].get("resolution") == "exact_job_id"
    ]
    selected = exact if exact else per_member
    if len(selected) > 1:
        raise HTTPException(409, "sub-agent conversation is ambiguous across members")
    member_sid, payload = selected[0]
    return {**payload, "member_sid": member_sid}
