"""Provide a read-only module directory for creature configuration.

Entries merge builtins, the workspace manifest, and installed packages while
retaining enough source and wiring metadata to construct valid config records.
"""

import asyncio

from fastapi import Depends, HTTPException

from kohakuterrarium.api.routes.catalog._deps import get_workspace_optional
from kohakuterrarium.api.routing import Router
from kohakuterrarium.llm.profiles.resolve import list_all as list_all_models
from kohakuterrarium.studio.catalog.builtins import (
    get_subagent_doc,
    get_tool_doc,
    list_builtin_plugin_entries,
    list_builtin_subagent_entries,
    list_builtin_tool_entries,
    list_universal_trigger_entries,
)
from kohakuterrarium.studio.catalog.catalog_sources import (
    dedupe_preserve_order,
    package_entries,
    workspace_manifest_entries,
)
from kohakuterrarium.studio.editors.plugin_hooks import PLUGIN_HOOKS
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.studio.identity.module_defaults import standings
from kohakuterrarium.utils.deferred import deferred

_list_embedding_presets = deferred(
    "kohakuterrarium.session.search.embedding:list_embedding_presets"
)

router = Router()


@router.get("/tools")
async def list_tools(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> list[dict]:
    """Builtin + workspace + installed-package tools."""
    out: list[dict] = list(list_builtin_tool_entries())

    out.extend(workspace_manifest_entries(ws, "tools"))
    out.extend(package_entries("tools"))

    out = dedupe_preserve_order(out)
    out.sort(key=lambda x: x["name"])
    return out


@router.get("/tools/{name}/doc")
async def get_tool_doc_route(name: str) -> dict:
    doc = get_tool_doc(name)
    if doc is None:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"no doc for tool {name!r}",
            },
        )
    return {"name": name, "doc": doc}


@router.get("/subagents")
async def list_subagents(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> list[dict]:
    out: list[dict] = list(list_builtin_subagent_entries())
    out.extend(workspace_manifest_entries(ws, "subagents"))
    out.extend(package_entries("subagents"))
    out = dedupe_preserve_order(out)
    out.sort(key=lambda x: x["name"])
    return out


@router.get("/subagents/{name}/doc")
async def get_subagent_doc_route(name: str) -> dict:
    doc = get_subagent_doc(name)
    if doc is None:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"no doc for subagent {name!r}",
            },
        )
    return {"name": name, "doc": doc}


@router.get("/triggers")
async def list_triggers(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> list[dict]:
    """Universal setup-tool triggers + workspace + package triggers."""
    out: list[dict] = list(list_universal_trigger_entries())
    out.extend(workspace_manifest_entries(ws, "triggers"))
    out.extend(package_entries("triggers"))
    out = dedupe_preserve_order(out)
    return out


@router.get("/plugins")
async def list_plugins(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> list[dict]:
    """Builtin + workspace + installed-package plugins."""
    now = await asyncio.to_thread(standings)
    out: list[dict] = [
        {**one, "standing": now.get(one["name"], "")}
        for one in list_builtin_plugin_entries()
    ]
    out.extend(workspace_manifest_entries(ws, "plugins"))
    out.extend(package_entries("plugins"))
    out = dedupe_preserve_order(out)
    out.sort(key=lambda x: x["name"])
    return out


@router.get("/inputs")
async def list_inputs(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> list[dict]:
    out = workspace_manifest_entries(ws, "inputs") + package_entries("inputs")
    out = dedupe_preserve_order(out)
    out.sort(key=lambda x: x["name"])
    return out


@router.get("/outputs")
async def list_outputs(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> list[dict]:
    out = workspace_manifest_entries(ws, "outputs") + package_entries("outputs")
    out = dedupe_preserve_order(out)
    out.sort(key=lambda x: x["name"])
    return out


@router.get("/models")
async def list_models() -> list[dict]:
    """List configured LLM profiles."""
    return list_all_models()


@router.get("/embedding_presets")
async def list_embedding_presets() -> dict:
    """List embedding presets grouped by provider family."""
    return _list_embedding_presets()


@router.get("/plugin_hooks")
async def list_plugin_hooks() -> list[dict]:
    return PLUGIN_HOOKS
