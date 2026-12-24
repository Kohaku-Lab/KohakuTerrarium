"""Starting points for new creatures and modules, and what each would write."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.routes.catalog._deps import get_workspace_optional
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.editors.starters import (
    UnknownStarterError,
    list_starters,
    starter_form,
)
from kohakuterrarium.studio.editors.codegen.module_class import class_of_module
from kohakuterrarium.studio.editors.utils_paths import sanitize_name
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.utils.deferred import deferred

get_codegen = deferred("kohakuterrarium.studio.editors.codegen.init:get_codegen")
render_creature = deferred(
    "kohakuterrarium.studio.editors.creatures_crud:render_creature"
)
render_module = deferred("kohakuterrarium.studio.editors.modules_crud:render_module")
config_var_of = deferred("kohakuterrarium.studio.editors.wiring:config_var_of")
wiring_entry = deferred("kohakuterrarium.studio.editors.wiring:wiring_entry")

router = Router()


class PreviewBody(BaseModel):
    kind: str
    id: str | None = None
    name: str
    base_config: str | None = None
    description: str = ""
    purpose: str = ""
    model: str = ""


def _bad(code: str, e: Exception) -> HTTPException:
    return HTTPException(400, detail={"code": code, "message": str(e)})


@router.get("")
async def get_starters(kind: str | None = None) -> list[dict]:
    try:
        return [s.as_dict() for s in list_starters(kind)]
    except UnknownStarterError as e:
        raise _bad("unknown_kind", e)


def _creature_preview(body: PreviewBody) -> dict:
    name = sanitize_name(body.name)
    rendered = render_creature(
        name,
        body.base_config,
        starter=body.id,
        description=body.description,
        purpose=body.purpose,
        model=body.model,
    )
    return {
        "files": [
            {"path": f"creatures/{name}/{rel}", "content": text}
            for rel, text in rendered.items()
        ]
    }


def _module_preview(body: PreviewBody, ws: Workspace | None) -> dict:
    name = sanitize_name(body.name)
    source = render_module(body.kind, name, body.id, body.description)
    rel = f"modules/{body.kind}/{name}.py"
    files = [{"path": rel, "content": source}]
    sidecars = getattr(get_codegen(body.kind), "sidecar_files", None)
    for suffix, text in (
        sidecars(starter_form(body.kind, body.id)) if sidecars else {}
    ).items():
        files.append({"path": f"modules/{body.kind}/{name}{suffix}", "content": text})
    prefix = ws.ref_prefix() if ws is not None else None  # type: ignore[attr-defined]
    ref = f"{prefix}/{rel}" if prefix else rel
    entry = wiring_entry(
        body.kind,
        name,
        ref,
        class_name=class_of_module(source, body.kind),
        config_var=config_var_of(source) if body.kind == "subagents" else None,
    )
    return {"files": files, "ref": ref, "entry": entry}


@router.post("/preview")
async def preview(
    body: PreviewBody, ws: Workspace | None = Depends(get_workspace_optional)
) -> dict:
    try:
        if body.kind == "creatures":
            return _creature_preview(body)
        return _module_preview(body, ws)
    except UnknownStarterError as e:
        raise _bad("unknown_starter", e)
    except ValueError as e:
        raise _bad("invalid_name", e)
