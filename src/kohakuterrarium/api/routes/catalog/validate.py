"""Validation routes — dry-run schema + reference validation."""

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError

from kohakuterrarium.api.routes.catalog._deps import get_workspace_to_read
from kohakuterrarium.api.routing import Router
from kohakuterrarium.bootstrap.subagents import unused_settings
from kohakuterrarium.builtins.subagent_catalog import list_builtin_subagents
from kohakuterrarium.builtins.tool_catalog import list_builtin_tools
from kohakuterrarium.core.config.load import parse_subagent_config
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.tool_names import REMOVED_TOOLS, current_tool_name

AgentConfigIn = deferred("kohakuterrarium.studio.editors.validators:AgentConfigIn")
in_all_languages = deferred("kohakuterrarium.core.config.words:in_all_languages")

router = Router()


def _said(rows: list[dict]) -> list[dict]:
    """``rows`` with their message in the languages of the page as ``said``."""
    return [row | {"said": in_all_languages(row["message"])} for row in rows]


class ValidateCreatureBody(BaseModel):
    config: dict = Field(default_factory=dict)


class ValidateModuleBody(BaseModel):
    kind: str
    source: str


@router.post("/creature")
async def validate_creature(
    body: ValidateCreatureBody, ws: Workspace = Depends(get_workspace_to_read)
) -> dict:
    """Run pydantic + reference validation over a creature config.

    ``warnings`` name settings that change nothing; they do not make it invalid.
    """
    errors: list[dict] = []

    # Reference checks rely on the normalized schema model.
    try:
        cfg = AgentConfigIn(**body.config)
    except ValidationError as e:
        for err in e.errors():
            errors.append(
                {
                    "code": "schema_error",
                    "field": ".".join(str(p) for p in err["loc"]),
                    "message": err["msg"],
                }
            )
        return {"ok": False, "errors": _said(errors), "warnings": []}

    builtin_tools = set(list_builtin_tools())
    builtin_subagents = set(list_builtin_subagents())

    for i, t in enumerate(cfg.tools):
        if t.type == "builtin" and t.name in REMOVED_TOOLS:
            continue
        if t.type == "builtin" and current_tool_name(t.name) not in builtin_tools:
            errors.append(
                {
                    "code": "unknown_builtin_tool",
                    "field": f"tools[{i}].name",
                    "value": t.name,
                    "message": f"no builtin tool named {t.name!r}",
                }
            )
        elif t.type == "custom" and not t.module:
            errors.append(
                {
                    "code": "missing_module",
                    "field": f"tools[{i}].module",
                    "message": "custom tool missing `module` path",
                }
            )

    for i, s in enumerate(cfg.subagents):
        if s.type == "builtin" and s.name not in builtin_subagents:
            errors.append(
                {
                    "code": "unknown_builtin_subagent",
                    "field": f"subagents[{i}].name",
                    "value": s.name,
                    "message": f"no builtin sub-agent named {s.name!r}",
                }
            )

    # The workspace root only establishes that relative prompt paths are meaningful here.
    if cfg.system_prompt_file and getattr(ws, "root_path", None):
        # Without a creature directory, validation can enforce portability but not existence.
        if cfg.system_prompt_file.startswith("/") or cfg.system_prompt_file.startswith(
            "\\"
        ):
            errors.append(
                {
                    "code": "absolute_prompt_path",
                    "field": "system_prompt_file",
                    "value": cfg.system_prompt_file,
                    "message": "system_prompt_file should be relative to the creature folder",
                }
            )

    warnings = [
        {
            "code": "unused_setting",
            "field": f"subagents[{i}]",
            "value": item.name,
            "message": note,
        }
        for i, entry in enumerate(body.config.get("subagents") or [])
        for item in [parse_subagent_config(entry)]
        for note in unused_settings(item)
    ]
    return {"ok": not errors, "errors": _said(errors), "warnings": _said(warnings)}


@router.post("/module")
async def validate_module(body: ValidateModuleBody) -> dict:
    """Validate a catalog module's kind and Python syntax."""
    if body.kind not in (
        "tools",
        "subagents",
        "triggers",
        "plugins",
        "inputs",
        "outputs",
    ):
        raise HTTPException(
            400,
            detail={
                "code": "unknown_kind",
                "message": f"unknown module kind: {body.kind!r}",
            },
        )
    try:
        compile(body.source, "<module>", "exec")
    except SyntaxError as e:
        return {
            "ok": False,
            "errors": [
                {
                    "code": "syntax_error",
                    "line": e.lineno,
                    "col": e.offset,
                    "message": str(e.msg),
                }
            ],
        }
    return {"ok": True, "errors": []}
