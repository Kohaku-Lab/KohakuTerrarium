"""Templates route — list + render the scaffolding templates."""

from fastapi import HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.utils.deferred import deferred

get_codegen = deferred("kohakuterrarium.studio.editors.codegen.init:get_codegen")
import_block = deferred("kohakuterrarium.studio.editors.templates:import_block")
render = deferred("kohakuterrarium.studio.editors.templates:render")

router = Router()


_TEMPLATES = [
    {
        "id": "tool-minimal",
        "kind": "tools",
        "label": "Minimal tool",
        "template": "tool.py.j2",
    },
    {
        "id": "creature-minimal",
        "kind": "creatures",
        "label": "Minimal creature",
        "template": "creature_config.yaml.j2",
    },
    {
        "id": "system-prompt",
        "kind": "creatures",
        "label": "System prompt starter",
        "template": "system_prompt.md.j2",
    },
]


def _defaults(template: str) -> dict:
    """Context keys a template's code generator supplies, so callers may omit them."""
    match template:
        case "tool.py.j2":
            return {
                "import_block": import_block(get_codegen("tools").BASE_IMPORTS),
                "needs_context": False,
                "parameters": None,
            }
        case "creature_config.yaml.j2":
            return {
                "base_config": None,
                "description": "",
                "model": "",
                "tools": [],
                "subagents": [],
            }
        case "system_prompt.md.j2":
            return {"purpose": ""}
    return {}


class RenderBody(BaseModel):
    id: str
    context: dict = Field(default_factory=dict)


@router.get("")
async def list_templates() -> list[dict]:
    return _TEMPLATES


@router.post("/render")
async def render_template(body: RenderBody) -> dict:
    t = next((t for t in _TEMPLATES if t["id"] == body.id), None)
    if t is None:
        raise HTTPException(
            404,
            detail={
                "code": "not_found",
                "message": f"no template with id {body.id!r}",
            },
        )
    try:
        out = render(t["template"], **{**_defaults(t["template"]), **body.context})
    except Exception as e:
        raise HTTPException(
            400,
            detail={
                "code": "render_failed",
                "message": error_text(e),
            },
        )
    return {"id": body.id, "source": out}
