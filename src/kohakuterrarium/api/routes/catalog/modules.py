"""Manage every supported workspace module kind through one router."""

import asyncio
from pathlib import Path

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.host_paths import (
    HostPaths,
    caller_limits,
    get_host_paths,
)
from kohakuterrarium.api.routes.catalog._deps import (
    get_workspace,
    get_workspace_to_read,
    not_written,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.editors.codegen.contract import (
    NotPythonError,
    RoundTripError,
)
from kohakuterrarium.studio.editors.starters import UnknownStarterError
from kohakuterrarium.studio.editors.workspace.manifest import KNOWN_KINDS, Workspace
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import Limits, under

check_module = deferred("kohakuterrarium.studio.editors.module_check:check_module")
try_tool = deferred("kohakuterrarium.studio.editors.tool_trial:try_tool")
_open_workspace = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)

router = Router()


class ScaffoldBody(BaseModel):
    name: str
    template: str | None = None
    description: str = ""
    plug_into: list[str] = Field(default_factory=list)


class PlugBody(BaseModel):
    creatures: list[str]


class SaveBody(BaseModel):
    """What the editor holds. In simple mode the form is written into ``raw_source``,
    or into the file when that is empty; no ``execute_body`` leaves the code as it is.
    """

    mode: str = "simple"
    form: dict = Field(default_factory=dict)
    execute_body: str | None = None
    raw_source: str = ""


class TryBody(BaseModel):
    """One call of a tool: its arguments, and the folder it works in."""

    args: dict = Field(default_factory=dict)
    pwd: str = ""


class DocSaveBody(BaseModel):
    """Write body for a tool / sub-agent skill-doc sidecar."""

    content: str = ""


def _check_kind(kind: str) -> None:
    if kind not in KNOWN_KINDS:
        raise HTTPException(
            400,
            detail={
                "code": "unknown_kind",
                "message": f"unknown module kind: {kind!r}",
                "valid_kinds": list(KNOWN_KINDS),
            },
        )


def _loaded(ws: Workspace, module: dict) -> dict:
    """``module`` for the editor, with what a copy of its file would be worth."""
    loads = ws.loads_as_copy(module["kind"], module["name"])
    return {**module, "copy_loads": loads}


@router.get("/{kind}")
async def list_modules(kind: str, ws: Workspace = Depends(get_workspace)) -> list[dict]:
    _check_kind(kind)
    return ws.list_modules(kind)


@router.get("/{kind}/{name}")
async def load_module(
    kind: str, name: str, ws: Workspace = Depends(get_workspace)
) -> dict:
    _check_kind(kind)
    try:
        return _loaded(ws, ws.load_module(kind, name))
    except FileNotFoundError:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"{kind}/{name} not found",
            },
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.post("/{kind}", status_code=201)
async def scaffold_module(
    kind: str, body: ScaffoldBody, ws: Workspace = Depends(get_workspace)
) -> dict:
    _check_kind(kind)
    try:
        return ws.scaffold_module(  # type: ignore[attr-defined]
            kind, body.name, body.template, body.plug_into, body.description
        )
    except FileExistsError:
        raise HTTPException(
            409,
            detail={
                "code": "name_exists",
                "message": f"{kind}/{body.name} already exists",
            },
        )
    except FileNotFoundError as e:
        raise HTTPException(
            404, detail={"code": "creature_not_found", "message": str(e)}
        )
    except UnknownStarterError as e:
        raise HTTPException(400, detail={"code": "unknown_starter", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.get("/{kind}/{name}/wiring")
async def module_wiring(
    kind: str, name: str, ws: Workspace = Depends(get_workspace)
) -> dict:
    """How a creature config loads this module, and which creatures do."""
    _check_kind(kind)
    try:
        info = ws.module_wiring(kind, name)  # type: ignore[attr-defined]
        return {**info, "users": ws.module_users(kind, name)}  # type: ignore[attr-defined]
    except FileNotFoundError:
        raise HTTPException(
            404, detail={"code": "not_found", "message": f"{kind}/{name} not found"}
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.post("/{kind}/{name}/copy", status_code=201)
async def copy_module(
    kind: str,
    name: str,
    ws: Workspace = Depends(get_workspace_to_read),
    paths: HostPaths = Depends(get_host_paths),
) -> dict:
    """Copy a module of the open workspace into the caller's own project.

    Answers with the copy, under a name that is free there, and the ``root`` it is in.
    """
    _check_kind(kind)

    def copy() -> dict:
        project = _open_workspace(paths.own_project(create=True))
        return {**project.take_module_copy(ws, kind, name), "root": project.root}

    try:
        return await asyncio.to_thread(copy)
    except FileNotFoundError:
        raise HTTPException(
            404, detail={"code": "not_found", "message": f"{kind}/{name} not found"}
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


async def _edit_wiring(kind: str, name: str, body: PlugBody, ws, plug: bool) -> dict:
    _check_kind(kind)
    try:
        edit = ws.plug_module if plug else ws.unplug_module
        changed = edit(kind, name, body.creatures)
        return {"changed": changed, "users": ws.module_users(kind, name)}
    except FileNotFoundError as e:
        raise HTTPException(404, detail={"code": "not_found", "message": str(e)})
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.post("/{kind}/{name}/check")
async def check(
    kind: str,
    name: str,
    ws: Workspace = Depends(get_workspace_to_read),
    limits: Limits | None = Depends(caller_limits),
) -> dict:
    """Compile and load the saved module as a creature would; ``{ok, errors, loaded}``."""
    _check_kind(kind)
    try:
        with under(limits):
            return await asyncio.to_thread(check_module, ws, kind, name)
    except FileNotFoundError:
        raise HTTPException(
            404, detail={"code": "not_found", "message": f"{kind}/{name} not found"}
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


def _open_try(body: TryBody, paths: HostPaths = Depends(get_host_paths)) -> TryBody:
    """What to try; 403 for a folder that is closed to the caller."""
    if body.pwd:
        paths.check(body.pwd, "write")
    return body


@router.post("/tools/{name}/try")
async def try_one(
    name: str,
    body: TryBody = Depends(_open_try),
    ws: Workspace = Depends(get_workspace_to_read),
    limits: Limits | None = Depends(caller_limits),
) -> dict:
    """Call the saved tool once; ``{ok, output, error, line, seconds}``."""
    folder = Path(body.pwd or ws.root).expanduser()
    try:
        with under(limits):
            return await asyncio.to_thread(try_tool, ws, name, body.args, folder)
    except FileNotFoundError:
        raise HTTPException(
            404, detail={"code": "not_found", "message": f"tools/{name} not found"}
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.post("/{kind}/{name}/plug")
async def plug_module(
    kind: str, name: str, body: PlugBody, ws: Workspace = Depends(get_workspace)
) -> dict:
    """Wire the module into the named workspace creatures."""
    return await _edit_wiring(kind, name, body, ws, plug=True)


@router.post("/{kind}/{name}/unplug")
async def unplug_module(
    kind: str, name: str, body: PlugBody, ws: Workspace = Depends(get_workspace)
) -> dict:
    """Remove the module from the named workspace creatures."""
    return await _edit_wiring(kind, name, body, ws, plug=False)


def _refused(e: ValueError) -> HTTPException:
    """Why a form and its source cannot be brought together."""
    if isinstance(e, NotPythonError):
        detail = {"code": "not_python", "message": str(e)}
        return HTTPException(
            422, {**detail, "line": e.line, "part": e.part, "reason": e.reason}
        )
    if isinstance(e, RoundTripError):
        return HTTPException(422, {"code": "roundtrip_failed", "message": str(e)})
    return HTTPException(400, {"code": "invalid_input", "message": str(e)})


@router.post("/{kind}/{name}/view")
async def view_module(
    kind: str,
    name: str,
    body: SaveBody,
    ws: Workspace = Depends(get_workspace_to_read),
) -> dict:
    """Unsaved edits as source and as form: what a save would write, not written."""
    _check_kind(kind)
    try:
        return ws.view_module(kind, name, body.model_dump())  # type: ignore[attr-defined]
    except ValueError as e:
        raise _refused(e)


@router.put("/{kind}/{name}")
async def save_module(
    kind: str,
    name: str,
    body: SaveBody,
    ws: Workspace = Depends(get_workspace),
) -> dict:
    _check_kind(kind)
    try:
        return _loaded(ws, ws.save_module(kind, name, body.model_dump()))
    except OSError as e:
        raise not_written(e)
    except ValueError as e:
        raise _refused(e)


@router.get("/{kind}/{name}/doc")
async def load_module_doc(
    kind: str,
    name: str,
    ws: Workspace = Depends(get_workspace),
) -> dict:
    _check_kind(kind)
    try:
        return ws.load_module_doc(kind, name)  # type: ignore[attr-defined]
    except FileNotFoundError:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"{kind}/{name} not found",
            },
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.put("/{kind}/{name}/doc")
async def save_module_doc(
    kind: str,
    name: str,
    body: DocSaveBody,
    ws: Workspace = Depends(get_workspace),
) -> dict:
    _check_kind(kind)
    try:
        return ws.save_module_doc(kind, name, body.content)  # type: ignore[attr-defined]
    except FileNotFoundError:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"{kind}/{name} not found — create the module first",
            },
        )
    except OSError as e:
        raise not_written(e)
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.delete("/{kind}/{name}")
async def delete_module(
    kind: str,
    name: str,
    confirm: bool = Query(False),
    ws: Workspace = Depends(get_workspace),
):
    _check_kind(kind)
    if not confirm:
        raise HTTPException(
            428,
            detail={
                "code": "confirm_required",
                "message": "pass ?confirm=true to delete",
            },
        )
    try:
        ws.delete_module(kind, name)
    except FileNotFoundError:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"{kind}/{name} not found",
            },
        )
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})
    return {"ok": True}
