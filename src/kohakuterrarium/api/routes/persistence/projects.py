"""Projects: list, add, change, and forget working-folder projects.

Mounted at ``/api/projects``. Thin adapter over
:mod:`kohakuterrarium.studio.persistence.projects`: the session directory and
the saved-projects file follow the request's L4 user, and running counts come
from the same rows ``GET /api/sessions/open`` returns.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.open_sessions import (
    build_open_session_rows,
)
from kohakuterrarium.api.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    ProjectsFileError,
)
from kohakuterrarium.studio.persistence import projects
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()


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


def _with_live(
    service: TerrariumService,
    session_dir: Path,
    op: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Call ``op(index, *args, live=..., **kwargs)`` for the request's sessions."""
    rows = build_open_session_rows(service, session_dir)
    index = get_session_index_default(session_dir)
    return _call(op, index, *args, live=projects.live_locations(rows), **kwargs)


async def project_rows(
    service: TerrariumService,
    session_dir: Path,
    user_id: int | None,
    *,
    include_hidden: bool,
) -> Any:
    """The user's projects with session counts, plus the unassigned tally."""
    return await run_in_persistence_executor(
        _with_live,
        service,
        session_dir,
        projects.list_projects,
        user_id=user_id,
        include_hidden=include_hidden,
    )


@router.get("")
async def list_projects(
    include_hidden: bool = False,
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Every project with session counts, plus the unassigned tally."""
    return await project_rows(
        service, session_dir, _user_id(user), include_hidden=include_hidden
    )


@router.post("")
async def add_project(
    req: ProjectCreateRequest,
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
    work: WorkFolders = Depends(get_work_folders),
):
    """Save a folder as a project; an already saved folder is returned."""
    path = await work.check(req.path, service=service, node=req.node or "_host")
    return await run_in_persistence_executor(
        _with_live,
        service,
        session_dir,
        projects.add_project,
        path,
        node=req.node,
        name=req.name,
        user_id=_user_id(user),
    )


@router.put("/order")
async def reorder_projects(
    req: ProjectOrderRequest,
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Replace the displayed order of one node and pin group."""
    return await run_in_persistence_executor(
        _with_live,
        service,
        session_dir,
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
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Return or initialize the stored order for a project's saved sessions."""
    return await run_in_persistence_executor(
        _with_live,
        service,
        session_dir,
        projects.get_session_order,
        project_id,
        user_id=_user_id(user),
    )


@router.put("/{project_id}/session-order")
async def set_session_order(
    project_id: str,
    req: SessionOrderRequest,
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Replace the stored order for a project's saved sessions."""
    return await run_in_persistence_executor(
        _with_live,
        service,
        session_dir,
        projects.set_session_order,
        project_id,
        req.order,
        user_id=_user_id(user),
    )


@router.patch("/{project_id}")
async def update_project(
    project_id: str,
    req: ProjectPatchRequest,
    session_dir: Path = Depends(resolve_request_session_dir),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Rename, pin, or hide a project; ``name: null`` restores the default."""
    return await run_in_persistence_executor(
        _with_live,
        service,
        session_dir,
        projects.update_project,
        project_id,
        req.model_dump(exclude_unset=True),
        user_id=_user_id(user),
    )


@router.delete("/{project_id}")
async def forget_project(
    project_id: str,
    session_dir: Path = Depends(resolve_request_session_dir),
    user: User | None = Depends(get_optional_user),
):
    """Forget a saved project; its sessions stay and it may reappear as found.

    ``session_dir`` is unused; resolving it applies the same L4 gate as the
    other project routes.
    """
    del session_dir
    return await run_in_persistence_executor(
        _call, projects.forget_project, project_id, user_id=_user_id(user)
    )
