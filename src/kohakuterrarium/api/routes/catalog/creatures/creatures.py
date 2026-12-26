"""Manage workspace creatures and prompt files without blocking the event loop."""

import asyncio
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routes.catalog._deps import (
    get_workspace,
    get_workspace_to_read,
    not_written,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import ConflictError, PackageError
from kohakuterrarium.packages.resolve import resolve_any_path
from kohakuterrarium.studio.editors.starters import UnknownStarterError
from kohakuterrarium.studio.editors.utils_paths import UnsafePath, sanitize_name
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.studio.editors.yaml.creature import InvalidConfig
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here
from kohakuterrarium.utils.deferred import deferred

_open_workspace = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)

router = Router()


class ScaffoldBody(BaseModel):
    """A new creature: from a starter, extending ``base_config``, or a fork.

    ``fork_from`` (a creature folder or ``@pkg/...`` ref) copies that creature
    and ignores the other seed fields.
    """

    name: str
    base_config: str | None = None
    description: str = ""
    starter: str | None = None
    purpose: str = ""
    model: str = ""
    fork_from: str | None = None


class SaveBody(BaseModel):
    config: dict = Field(default_factory=dict)
    #: A text for each file, None for one that goes.
    prompts: dict[str, str | None] = Field(default_factory=dict)
    #: The settings that go, each as the keys that lead to it.
    removed: list[list[str]] = Field(default_factory=list)
    #: The ``state`` of the creature as it was read; one that is another now is not saved.
    seen: str = ""


class PromptBody(BaseModel):
    content: str


def _check_source(paths: HostPaths, ws: Workspace, name: str, source: Any) -> None:
    """403 when the caller may not read the creature ``source`` that ``name`` is made of."""
    if not source or not isinstance(source, str):
        return
    try:
        folder = resolve_any_path(source)
    except PackageError:
        return
    paths.check(Path(ws.root) / "creatures" / name / folder)


@router.get("")
async def list_creatures(ws: Workspace = Depends(get_workspace)) -> list[dict]:
    return await asyncio.to_thread(ws.list_creatures)


@router.get("/{name}")
async def load_creature(name: str, ws: Workspace = Depends(get_workspace)) -> dict:
    try:
        return await asyncio.to_thread(ws.load_creature, name)
    except InvalidConfig as e:
        raise HTTPException(400, detail={"code": "invalid_config", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "unsafe_path", "message": str(e)})
    except FileNotFoundError:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"creature {name!r} not found",
            },
        )


async def _same_face(service: Any, source: Path, copy: str) -> None:
    """A copy of a creature is shown with the picture of the one it was made of."""
    if runs_here(service):
        place = str(source.expanduser().resolve())
        await ask_here(service, "raising.copied", source=place, copy=copy)


@router.post("", status_code=201)
async def scaffold_creature(
    body: ScaffoldBody,
    ws: Workspace = Depends(get_workspace),
    paths: HostPaths = Depends(get_host_paths),
    service: Callable[[], Any] = Depends(get_service_factory),
) -> dict:
    for source in (body.fork_from, body.base_config):
        _check_source(paths, ws, body.name, source)
    try:
        if body.fork_from:
            made = await asyncio.to_thread(
                ws.fork_creature, body.name, body.fork_from  # type: ignore[attr-defined]
            )
            source = await asyncio.to_thread(resolve_any_path, body.fork_from)
            await _same_face(service(), source, made["path"])
            return made
        return await asyncio.to_thread(
            ws.scaffold_creature,
            body.name,
            body.base_config,
            starter=body.starter,
            description=body.description,
            purpose=body.purpose,
            model=body.model,
        )
    except FileExistsError:
        raise HTTPException(
            409,
            detail={
                "code": "name_exists",
                "message": f"creature {body.name!r} already exists",
            },
        )
    except FileNotFoundError as e:
        raise HTTPException(404, detail={"code": "source_not_found", "message": str(e)})
    except UnknownStarterError as e:
        raise HTTPException(400, detail={"code": "unknown_starter", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.post("/{name}/copy", status_code=201)
async def copy_creature(
    name: str,
    ws: Workspace = Depends(get_workspace_to_read),
    paths: HostPaths = Depends(get_host_paths),
    service: Callable[[], Any] = Depends(get_service_factory),
) -> dict:
    """Copy a creature of the open workspace into the caller's own project.

    Answers with the copy, under a name that is free there, and the ``root`` it is in.
    """

    def copy() -> dict:
        project = _open_workspace(paths.own_project(create=True))
        return {**project.take_copy(ws, name), "root": project.root}

    try:
        made = await asyncio.to_thread(copy)
        source = Path(ws.root) / "creatures" / name
        await _same_face(service(), source, made["path"])
        return made
    except InvalidConfig as e:
        raise HTTPException(400, detail={"code": "invalid_config", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "unsafe_path", "message": str(e)})
    except FileNotFoundError as e:
        raise HTTPException(404, detail={"code": "not_found", "message": str(e)})


@router.put("/{name}")
async def save_creature(
    name: str,
    body: SaveBody,
    ws: Workspace = Depends(get_workspace),
    paths: HostPaths = Depends(get_host_paths),
) -> dict:
    _check_source(paths, ws, name, body.config.get("base_config"))
    try:
        return await asyncio.to_thread(
            ws.save_creature,
            name,
            {
                "config": body.config,
                "prompts": body.prompts,
                "removed": body.removed,
                "seen": body.seen,
            },
        )
    except ConflictError as e:
        raise HTTPException(
            409, detail={"code": "changed_meanwhile", "message": str(e)}
        )
    except OSError as e:
        raise not_written(e)
    except InvalidConfig as e:
        raise HTTPException(400, detail={"code": "invalid_config", "message": str(e)})
    except (UnsafePath, ValueError) as e:
        raise HTTPException(400, detail={"code": "unsafe_path", "message": str(e)})


@router.delete("/{name}")
async def delete_creature(
    name: str,
    confirm: bool = Query(False),
    ws: Workspace = Depends(get_workspace),
    service: Callable[[], Any] = Depends(get_service_factory),
):
    if not confirm:
        raise HTTPException(
            428,
            detail={
                "code": "confirm_required",
                "message": "pass ?confirm=true to delete",
            },
        )
    try:
        await asyncio.to_thread(ws.delete_creature, name)
    except FileNotFoundError:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"creature {name!r} not found",
            },
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})
    at = {"folder": str(ws.creatures_dir / sanitize_name(name)), "workspace": ws.root}
    # A server without an engine here has loaded nothing of it.
    with suppress(KeyError):
        await ask_here(service(), "raising.forget", at=at)
    return {"ok": True}


@router.get("/{name}/prompts/{rel:path}")
async def read_prompt(
    name: str, rel: str, ws: Workspace = Depends(get_workspace)
) -> dict:
    try:
        content = await asyncio.to_thread(ws.read_prompt, name, rel)
    except FileNotFoundError:
        raise HTTPException(404, detail={"code": "not_found", "message": rel})
    except (UnsafePath, ValueError) as e:
        raise HTTPException(400, detail={"code": "unsafe_path", "message": str(e)})
    return {"path": rel, "content": content}


@router.put("/{name}/prompts/{rel:path}")
async def write_prompt(
    name: str,
    rel: str,
    body: PromptBody,
    ws: Workspace = Depends(get_workspace),
) -> dict:
    try:
        await asyncio.to_thread(ws.write_prompt, name, rel, body.content)
    except (UnsafePath, ValueError) as e:
        raise HTTPException(400, detail={"code": "unsafe_path", "message": str(e)})
    return {"ok": True, "path": rel}
