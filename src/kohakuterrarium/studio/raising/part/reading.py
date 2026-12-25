"""What the page of one part of a creature shows.

The loaded trial tells it when it has the files as they are. Otherwise it is read from
the source, without running it, and from what KT and the installed packages bring.
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.bootstrap.plugins import load_plugin
from kohakuterrarium.bootstrap.subagents import create_subagent_config
from kohakuterrarium.bootstrap.tools import create_tool
from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.schemas import tool_parameters
from kohakuterrarium.errors import InvalidRequestError, KTError, NotFoundError
from kohakuterrarium.skills import load_skill_from_path
from kohakuterrarium.studio.catalog.introspect import custom_schema
from kohakuterrarium.studio.catalog.plugin_steps import steps_in_class, steps_of
from kohakuterrarium.studio.editors.tool_params import schema_to_rows
from kohakuterrarium.studio.raising.facts.skills import skills_of
from kohakuterrarium.studio.raising.part.entry import (
    KINDS,
    Part,
    code_at,
    find_part,
    users_of,
)
from kohakuterrarium.studio.raising.sessions import TRIAL, Raising
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.language import with_words

logger = get_logger(__name__)


async def read_part(
    raising: Raising, kind: str, name: str, creature: str = ""
) -> dict[str, Any]:
    """The part ``name`` of the creature, in a team of its member ``creature``.

    ``{kind, name, description, origin, file, own, module, users}`` and what the kind
    has: ``gets`` of a tool; ``hooks``, ``brings``, ``options``, ``values`` and ``on`` of
    a plugin; ``prompt``, ``prompt_file``, ``tools`` and ``model`` of a sub-agent;
    ``body`` of a skill. ``file`` is "" for code that is not of this workspace, ``own``
    says that it lies in the folder of the creature.
    """
    part = await asyncio.to_thread(part_of, raising, kind, name, creature)
    if kind != "skill" and part.entry is None:
        # Only the loaded creature has what its plugins and KT bring.
        await raising.open(TRIAL)
    agent = await raising.trial_agent(creature)
    works_in = await raising.works_in()
    return await asyncio.to_thread(_told, part, agent, works_in)


def part_of(raising: Raising, kind: str, name: str, creature: str) -> Part:
    """What the files say of a part (requires blocking)."""
    if kind not in KINDS:
        raise InvalidRequestError(f"A creature has no parts of the kind {kind!r}")
    config = raising.files.config_of(creature)
    folder = raising.files.folder_of(creature) or raising.folder
    return find_part(kind, name, config, folder, raising.workspace)


def _told(part: Part, agent: Any, works_in: Path) -> dict[str, Any]:
    if part.kind == "skill":
        return _skill(part, works_in)
    module = part.module()
    read = {"tool": _tool, "subagent": _subagent, "plugin": _plugin}[part.kind]
    found = read(part, module, agent)
    if found is None:
        if part.entry is None:
            raise NotFoundError(f"The creature has no {part.kind} {part.name!r}")
        found = {}
    form = (module or {}).get("form") or {}
    return {
        "kind": part.kind,
        "name": part.name,
        "description": form.get("description") or "",
        "origin": _origin(part, agent),
        "file": part.code.name if part.code else "",
        "own": bool(part.code and part.code.own),
        "module": module,
        "users": users_of(part),
        **found,
    }


def _origin(part: Part, agent: Any) -> dict[str, str]:
    """Where it is from: creature, workspace, package, builtin, plugin, mcp, project."""
    if part.code is not None:
        return {"kind": "creature" if part.code.own else "workspace", "name": ""}
    if part.package:
        return {"kind": "package", "name": part.package}
    registry = agent.registry if agent is not None else Registry()
    origin = None
    if part.kind == "tool":
        origin = registry.get_origin(part.name)
    elif part.kind == "subagent":
        origin = registry.get_subagent_origin(part.name)
    kind, name = (origin.kind, origin.name) if origin else ("builtin", "")
    if kind == "custom" or getattr(part.entry, "type", "") == "custom":
        return {"kind": "creature", "name": ""}
    return {"kind": "builtin" if kind == "runtime" else kind, "name": name}


# ── a tool ───────────────────────────────────────────────────────


def _tool(part: Part, module: Any, agent: Any) -> dict[str, Any] | None:
    """What it is for, and its arguments as rows, None while nobody can say them."""
    registry = agent.registry if agent is not None else None
    if registry is None or registry.get_tool(part.name) is None:
        if part.code is not None:
            simple = module["mode"] == "simple" and module["form"]["params_editable"]
            return {"gets": module["form"]["params"] if simple else None}
        registry = Registry()
        made = _made(create_tool, part)
        if made is None:
            return None if part.entry is None else {"gets": None}
        registry.register_tool(made)
    info = registry.get_tool_info(part.name)
    rows = schema_to_rows(tool_parameters(registry, part.name))
    return {
        "description": info.description if info else "",
        "gets": [{**row, "type_hint": _type(row["type_hint"])} for row in rows],
    }


def _type(hint: Any) -> str:
    """The type of an argument that may name several."""
    if isinstance(hint, list):
        return next((one for one in hint if one != "null"), "string")
    return hint if isinstance(hint, str) else "string"


def _made(make: Any, part: Part, **given: Any) -> Any:
    """What KT or a package makes of the entry; None when it cannot."""
    if part.entry is None:
        return None
    try:
        return make(part.entry, ModuleLoader(part.folder), **given)
    except (KTError, ImportError) as exc:
        logger.warning("A part is shown without its facts", error=str(exc))
        return None


# ── a sub-agent ──────────────────────────────────────────────────


def _subagent(part: Part, module: Any, agent: Any) -> dict[str, Any] | None:
    made = agent.registry.get_subagent(part.name) if agent is not None else None
    if made is None and part.code is None:
        made = _made(create_subagent_config, part, creature=part.config)
        if made is None:
            return None
    if made is None:
        form = module["form"]
        return {
            "prompt": form.get("system_prompt") or "",
            "prompt_file": "",
            "tools": form.get("tools") or [],
            "model": form.get("model") or "",
        }
    file = prompt_file(part, made)
    return {
        "description": made.description,
        "prompt": file.text() if file else made.system_prompt,
        "prompt_file": file.name if file else "",
        "tools": list(made.tools),
        "model": made.model or "",
    }


def prompt_file(part: Part, made: Any) -> Any:
    """The file with the prompt of the sub-agent when it is of this workspace."""
    if made.system_prompt or not made.prompt_file:
        return None
    path = part.folder / made.prompt_file
    return code_at(path, part.folder, part.workspace) if path.is_file() else None


# ── a plugin ─────────────────────────────────────────────────────


def _plugin(part: Part, module: Any, agent: Any) -> dict[str, Any] | None:
    entry = part.entry or {}
    plugin = agent.plugins.get_plugin(part.name) if agent is not None else None
    if plugin is None and part.code is None:
        plugin = load_plugin(part.name)
    if plugin is None and part.code is None:
        return None if part.entry is None else {"hooks": [], "brings": []}
    on = entry.get("enabled") is not False
    if agent is not None and agent.plugins.get_plugin(part.name) is not None:
        on = agent.plugins.is_enabled(part.name)
    schema = _options(plugin)
    if schema is None and part.code is not None:
        source, sidecar = part.code.text(), (module["form"] or {}).get("options_schema")
        schema = custom_schema(source, part.code.class_name or None, sidecar or None)
    steps = (
        steps_of(plugin)
        if plugin is not None
        else steps_in_class(part.code.text(), module["form"].get("class_name") or "")
    )
    said = {"description": plugin.description} if _describes(plugin) else {}
    return {
        **steps,
        **said,
        "on": on,
        "options": schema or {"params": [], "warnings": []},
        "values": dict(entry.get("options") or {}),
    }


def _describes(plugin: Any) -> bool:
    return bool(getattr(plugin, "description", ""))


def _options(plugin: Any) -> dict[str, Any] | None:
    """The options a plugin declares itself."""
    schema = type(plugin).option_schema() if plugin is not None else None
    if not schema:
        return None
    words = with_words(schema, plugin.option_words)
    return {"params": [], "warnings": [], "schema": words}


# ── a skill ──────────────────────────────────────────────────────


def _skill(part: Part, works_in: Path) -> dict[str, Any]:
    listed = skills_of(part.config, part.folder, works_in)
    found = next((one for one in listed if one["name"] == part.name), None)
    if found is None:
        raise NotFoundError(f"The creature has no skill {part.name!r}")
    file = skill_file(part, found)
    kind, _, name = found["origin"].partition(":")
    return {
        "kind": part.kind,
        "name": part.name,
        "description": found["description"],
        "origin": {"kind": kind, "name": name},
        "file": file.name if file else "",
        "own": bool(file and file.own),
        "module": None,
        "users": users_of(part) if kind in ("creature", "package") else [],
        "body": found["body"],
        "paths": found["paths"],
    }


def skill_file(part: Part, found: dict[str, Any]) -> Any:
    """The file of a skill when it lies in the creature or in the workspace."""
    if not found["base_dir"]:
        return None
    base = Path(found["base_dir"])
    for path in (base / "SKILL.md", base / f"{part.name}.md", *base.glob("*.md")):
        if not path.is_file():
            continue
        there = load_skill_from_path(path, origin="", default_name=_default_name(path))
        if there is not None and there.name == part.name:
            return code_at(path, part.folder, part.workspace)
    return None


def _default_name(path: Path) -> str:
    return path.parent.name if path.name == "SKILL.md" else path.stem


__all__ = ["part_of", "prompt_file", "read_part", "skill_file"]
