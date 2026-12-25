"""Schema route — returns the param list for a module entry.

Built-in schemas are pure-Python introspection (cheap). A plugin of KT or of a package
says its own in ``schema``, as its editor in the settings has it. Custom/package
schemas read source files + optional ``<stem>.schema.json`` sidecars,
so the resolution path goes through ``asyncio.to_thread``.
"""

import asyncio
import json
from pathlib import Path

from fastapi import Depends
from pydantic import BaseModel

from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.routes.catalog._deps import get_workspace_to_read
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.editors.codegen.module_class import class_of_module
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.studio.editors.workspace.wiring import declared_class
from kohakuterrarium.utils.deferred import deferred

_SCHEMAS = "kohakuterrarium.studio.catalog.introspect"
builtin_schema = deferred(f"{_SCHEMAS}:builtin_schema")
custom_schema = deferred(f"{_SCHEMAS}:custom_schema")
plugin_schema = deferred(f"{_SCHEMAS}:plugin_schema")
resolve_module_source = deferred(f"{_SCHEMAS}:resolve_module_source")

router = Router()


class ModuleSchemaRequest(BaseModel):
    kind: str  # Catalog module category used for schema introspection.
    name: str = ""
    type: str = "builtin"  # Selects builtin introspection or source resolution.
    module: str | None = None
    class_name: str | None = None


def _resolve_custom_schema_sync(
    root,
    module: str,
    class_name: str | None,
    kind: str,
    declared: str | None = None,
) -> dict:
    source = resolve_module_source(root, module)
    if source is None:
        return {
            "params": [],
            "warnings": [
                {
                    "code": "module_not_found",
                    "message": f"could not resolve {module!r}",
                }
            ],
        }
    class_name = class_name or class_of_module(source, kind, declared)
    sidecar_schema = None
    if kind == "plugins":
        sidecar_schema = _load_plugin_sidecar(root, module)
    return custom_schema(source, class_name, sidecar_schema=sidecar_schema)


def _declared(ws: Workspace, req: ModuleSchemaRequest) -> str | None:
    """The class that the manifest of the workspace names, of one of its own modules."""
    try:
        return declared_class(ws, req.kind, req.name)
    except (FileNotFoundError, ValueError):
        return None


@router.post("")
async def module_schema(
    req: ModuleSchemaRequest,
    ws: Workspace = Depends(get_workspace_to_read),
    paths: HostPaths = Depends(get_host_paths),
) -> dict:
    # Trigger tools expose no editable options because runtime add_* calls supply them.
    if req.type == "trigger":
        return builtin_schema("tools")

    if req.kind == "plugins" and req.type in ("builtin", "package"):
        declared = await asyncio.to_thread(plugin_schema, req.name, req.module)
        if declared is not None:
            return declared

    if req.type == "builtin":
        return builtin_schema(req.kind)

    if req.type in ("custom", "package"):
        if not req.module:
            return {
                "params": [],
                "warnings": [
                    {
                        "code": "missing_module",
                        "message": "custom / package entry is missing `module`",
                    }
                ],
            }
        named = {"path": req.module}
        await asyncio.to_thread(paths.check_values, named, base=ws.root_path)
        return await asyncio.to_thread(
            _resolve_custom_schema_sync,
            ws.root_path,
            req.module,
            req.class_name,
            req.kind,
            await asyncio.to_thread(_declared, ws, req),
        )

    return {"params": [], "warnings": []}


def _load_plugin_sidecar(root, module: str) -> list | None:
    """Read a plugin schema sidecar, falling back to signature introspection."""
    if not module:
        return None
    candidate = Path(root) / (module.replace(".", "/") + ".schema.json")
    if not candidate.is_file():
        return None
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, list) else None
