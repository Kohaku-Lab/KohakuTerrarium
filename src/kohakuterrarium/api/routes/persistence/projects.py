"""Projects: list, add, change, and forget working-folder projects.

Mounted at ``/api/projects``. Thin adapter over
:mod:`kohakuterrarium.studio.persistence.projects`: the saved-projects file
follows the request's L4 user, sessions are counted as ``GET /api/sessions`` lists
them, and running ones as ``GET /api/sessions/open`` does.
"""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.open_sessions import (
    build_open_session_rows,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.api.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    ProjectsFileError,
)
from kohakuterrarium.studio.persistence import projects
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class ProjectCreateRequest(BaseModel):
    """Body of ``POST /api/projects``."""

    path: str
    node: str | None = None
    name: str | None = None


class ProjectPatchRequest(BaseModel):
    """Body of ``PATCH /api/projects/{id}``; only sent fields change."""

    name: str | None = None
    pinned: bool = False
    hidden: bool = False


class ProjectOrderEntry(BaseModel):
    id: str
    path: str | None = None
    node: str | None = None


class ProjectOrderRequest(BaseModel):
    order: list[ProjectOrderEntry]
    node: str | None = None
    pinned: bool = False
    include_hidden: bool = False


class SessionOrderRequest(BaseModel):
    order: list[
        Annotated[str, StringConstraints(strict=True, min_length=1, max_length=255)]
    ] = Field(max_length=10_000)


def _user_id(user: User | None) -> int | None:
    return user.id if user is not None else None


def _call(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a projects operation, mapping its typed errors to HTTP."""
    try:
        return fn(*args, **kwargs)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidRequestError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ProjectsFileError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


async def _with_live(
    service: TerrariumService,
    folders: SessionFolders,
    op: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Call ``op(index, *args, live=..., **kwargs)`` for the request's sessions."""
    facts = await live_facts(service)

    def run() -> Any:
        rows = build_open_session_rows(service, folders.own, facts)
        live = projects.live_locations(rows)
        return _call(op, folders.index(), *args, live=live, **kwargs)

    return await run_in_persistence_executor(run)


async def project_rows(
    service: TerrariumService,
    folders: SessionFolders,
    user_id: int | None,
    *,
    include_hidden: bool,
) -> Any:
    """The user's projects with session counts, plus the unassigned tally."""
    return await _with_live(
        service,
        folders,
        projects.list_projects,
        user_id=user_id,
        include_hidden=include_hidden,
    )


@router.get("")
async def list_projects(
    include_hidden: bool = False,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Every project with session counts, plus the unassigned tally."""
    return await project_rows(
        service, folders, _user_id(user), include_hidden=include_hidden
    )


@router.post("")
async def add_project(
    req: ProjectCreateRequest,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
    work: WorkFolders = Depends(get_work_folders),
):
    """Save a folder as a project; an already saved folder is returned."""
    path = await work.check(req.path, service=service, node=req.node or "_host")
    return await _with_live(
        service,
        folders,
        projects.add_project,
        path,
        node=req.node,
        name=req.name,
        user_id=_user_id(user),
    )


@router.put("/order")
async def reorder_projects(
    req: ProjectOrderRequest,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Replace the displayed order of one node and pin group."""
    return await _with_live(
        service,
        folders,
        projects.reorder_projects,
        [entry.model_dump(exclude_unset=True) for entry in req.order],
        node=req.node,
        pinned=req.pinned,
        include_hidden=req.include_hidden,
        user_id=_user_id(user),
    )


@router.get("/{project_id}/session-order")
async def get_session_order(
    project_id: str,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Return or initialize the stored order for a project's saved sessions."""
    return await _with_live(
        service,
        folders,
        projects.get_session_order,
        project_id,
        user_id=_user_id(user),
    )


@router.put("/{project_id}/session-order")
async def set_session_order(
    project_id: str,
    req: SessionOrderRequest,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Replace the stored order for a project's saved sessions."""
    return await _with_live(
        service,
        folders,
        projects.set_session_order,
        project_id,
        req.order,
        user_id=_user_id(user),
    )


@router.patch("/{project_id}")
async def update_project(
    project_id: str,
    req: ProjectPatchRequest,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Rename, pin, or hide a project; ``name: null`` restores the default."""
    return await _with_live(
        service,
        folders,
        projects.update_project,
        project_id,
        req.model_dump(exclude_unset=True),
        user_id=_user_id(user),
    )


@router.delete("/{project_id}")
async def forget_project(
    project_id: str,
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """Forget a saved project; its sessions stay and it may reappear as found.

    ``folders`` is unused; resolving it applies the same L4 gate as the
    other project routes.
    """
    del folders
    return await run_in_persistence_executor(
        _call, projects.forget_project, project_id, user_id=_user_id(user)
    )
