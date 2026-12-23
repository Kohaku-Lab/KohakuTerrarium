"""Codegen for ``BasePlugin`` subclasses.

Enabled hooks are rendered as asynchronous methods; omitted hooks inherit
``BasePlugin`` defaults. Parsing collects known hook bodies; updates write, add and
remove single hooks and leave every other line of the module.
"""

import json

import libcst as cst

from kohakuterrarium.studio.editors.codegen.common import (
    class_members,
    first_class,
    has_method,
    parse,
    parse_body,
    read_method_body,
    read_property_string,
    set_class_value,
    string_node,
    with_members,
)
from kohakuterrarium.studio.editors.codegen.edits import (
    close_class,
    ensure_import,
    form_edits,
    open_class,
    read_description,
    same_body,
    set_method_body,
    write_description,
)
from kohakuterrarium.studio.editors.plugin_hooks import PLUGIN_HOOKS
from kohakuterrarium.studio.editors.templates import import_block, render

# Keep this set aligned with ``PLUGIN_HOOKS`` so parsing and rendering agree.
_HOOK_NAMES = {
    "on_load",
    "on_unload",
    "pre_llm_call",
    "post_llm_call",
    "pre_tool_execute",
    "post_tool_execute",
    "pre_subagent_run",
    "post_subagent_run",
    "on_agent_start",
    "on_agent_stop",
    "on_call_end",
    "on_event",
    "on_interrupt",
    "on_task_promoted",
    "on_compact_start",
    "on_compact_end",
}


_BASE_IMPORTS = [
    "from typing import Any",
    "from kohakuterrarium.modules.plugin.base import BasePlugin",
    "from kohakuterrarium.utils.logging import get_logger",
]
_PLUGIN_BASE = "kohakuterrarium.modules.plugin.base"
_CONTEXT_IMPORT = f"from {_PLUGIN_BASE} import PluginContext"


def render_new(form: dict) -> str:
    """Scaffold a plugin from identity, priority, hooks, and option metadata.

    ``imports`` adds module-level import lines to the standard ones.
    """
    name = form.get("name", "my_plugin")
    class_name = form.get("class_name") or _to_class_name(name)
    priority = int(form.get("priority", 50))
    description = form.get("description", "TODO: describe this plugin")
    enabled_hooks = form.get("enabled_hooks") or []

    hooks = [_hook_context(h) for h in enabled_hooks]
    base = list(_BASE_IMPORTS)
    if any("PluginContext" in h["args_signature"] for h in hooks):
        base.append(_CONTEXT_IMPORT)

    return render(
        "plugin.py.j2",
        name=name,
        class_name=class_name,
        priority=priority,
        description=description,
        enabled_hooks=hooks,
        import_block=import_block(base, form.get("imports")),
    )


def sidecar_files(form: dict) -> dict[str, str | None]:
    """Return the plugin option-schema sidecar; None removes it, for no options.

    Plugin constructors conventionally accept an opaque options mapping, so the
    sidecar preserves per-key metadata that cannot be recovered from signatures.
    """
    schema = form.get("options_schema")
    if not isinstance(schema, list):
        return {}
    if not schema:
        return {".schema.json": None}
    normalized = [_normalize_schema_param(p) for p in schema if isinstance(p, dict)]
    if not normalized:
        return {}
    return {".schema.json": json.dumps(normalized, indent=2) + "\n"}


def _normalize_schema_param(p: dict) -> dict:
    """Normalize an option descriptor and discard unsupported keys."""
    return {
        "name": p.get("name", ""),
        "type_hint": p.get("type_hint") or "",
        "default": p.get("default"),
        "required": bool(p.get("required")),
        "description": p.get("description") or "",
    }


def update_existing(source: str, form: dict, execute_body: str | None) -> str:
    """Write what the form changed into the source, leaving the rest of it.

    ``enabled_hooks`` is the whole list: a hook it omits is removed, one without a
    ``body`` keeps the body it has. ``execute_body`` is ignored; a plugin has hooks.
    """
    del execute_body
    read = parse_back(source)
    tree, klass = open_class(source, read)
    edits = form_edits(read["form"], form)

    if "priority" in edits:
        value = cst.parse_expression(str(int(edits["priority"])))
        klass = set_class_value(klass, "priority", value)
    if "name" in edits:
        klass = set_class_value(klass, "name", string_node(str(edits["name"])))
    if "enabled_hooks" in edits:
        hooks = edits["enabled_hooks"] or []
        added = [_hook_context(h) for h in hooks if not has_method(klass, h["name"])]
        klass = _write_hooks(klass, hooks, read["form"])
        if any("PluginContext" in h["args_signature"] for h in added):
            tree = ensure_import(tree, _PLUGIN_BASE, "PluginContext")
    tree = close_class(tree, klass, form.get("class_name"))
    if "description" in edits:
        tree = write_description(tree, str(edits["description"] or ""))
    return tree.code


def _write_hooks(klass: cst.ClassDef, hooks: list[dict], read: dict) -> cst.ClassDef:
    """``klass`` with exactly ``hooks``; ``read`` is the form it has now."""
    wanted = {h["name"] for h in hooks}
    bodies = {h["name"]: h["body"] for h in read["enabled_hooks"]}
    members = [
        node
        for node in class_members(klass)
        if not (
            isinstance(node, cst.FunctionDef)
            and node.name.value in bodies
            and node.name.value not in wanted
        )
    ]
    klass = with_members(klass, members or [cst.parse_statement("pass")])
    for hook in hooks:
        name, body = hook["name"], hook.get("body")
        if not has_method(klass, name):
            klass = with_members(klass, [*class_members(klass), _hook_method(hook)])
        elif body is not None and not same_body(body, bodies.get(name)):
            klass = set_method_body(klass, name, body)
    return klass


def _hook_method(hook: dict) -> cst.BaseStatement:
    """A new hook method with the signature the catalog gives it."""
    spec = _hook_context(hook)
    head = (
        f"async def {spec['name']}(self{spec['args_signature']}){spec['return_hint']}"
    )
    return cst.parse_statement(f"{head}:\n    pass\n").with_changes(
        leading_lines=[cst.EmptyLine(indent=False)],
        body=parse_body(hook.get("body") or "", spec["name"]),
    )


def parse_back(source: str, sidecar_schema: list | None = None) -> dict:
    """Extract plugin identity, enabled hooks, and optional schema metadata.

    A valid sidecar schema is normalized into form state for subsequent saves.
    """
    warnings: list[dict] = []

    try:
        tree = parse(source)
    except Exception as e:
        return _raw_envelope(f"parse failed: {e}")

    klass = _pick_plugin_class(tree)
    if klass is None:
        return _raw_envelope("no BasePlugin-shaped class found")

    name = read_property_string(klass, "name") or ""
    priority = _read_int_attr(klass, "priority", default=50)

    enabled: list[dict] = []
    for node in klass.body.body:
        if isinstance(node, cst.FunctionDef) and node.name.value in _HOOK_NAMES:
            body_src = read_method_body(klass, node.name.value) or ""
            enabled.append(
                {
                    "name": node.name.value,
                    "body": body_src.rstrip(),
                }
            )

    options_schema: list[dict] = []
    if isinstance(sidecar_schema, list):
        options_schema = [
            _normalize_schema_param(p) for p in sidecar_schema if isinstance(p, dict)
        ]

    return {
        "mode": "simple",
        "form": {
            "class_name": klass.name.value,
            "name": name,
            "priority": priority,
            "description": read_description(tree),
            "enabled_hooks": enabled,
            "options_schema": options_schema,
        },
        "execute_body": "",
        "warnings": warnings,
    }


def _hook_context(h: dict) -> dict:
    """Attach catalog signature metadata to an enabled hook."""
    spec = next((s for s in PLUGIN_HOOKS if s["name"] == h["name"]), None)
    if spec is None:
        # Preserve unknown hooks with a minimal signature instead of dropping them.
        return {
            "name": h["name"],
            "args_signature": "",
            "return_hint": "",
            "body": h.get("body", "return None"),
        }
    return {
        "name": spec["name"],
        "args_signature": spec["args_signature"],
        "return_hint": spec["return_hint"],
        "body": h.get("body") or "return None",
    }


def _pick_plugin_class(tree: cst.Module) -> cst.ClassDef | None:
    for node in tree.body:
        if isinstance(node, cst.ClassDef):
            for b in node.bases or ():
                v = b.value
                if isinstance(v, cst.Name) and v.value == "BasePlugin":
                    return node
                if (
                    isinstance(v, cst.Attribute)
                    and isinstance(v.attr, cst.Name)
                    and v.attr.value == "BasePlugin"
                ):
                    return node
    return first_class(tree)


def _read_int_attr(klass: cst.ClassDef, attr: str, *, default: int) -> int:
    for node in klass.body.body:
        if not isinstance(node, cst.SimpleStatementLine):
            continue
        for stmt in node.body:
            if not isinstance(stmt, (cst.Assign, cst.AnnAssign)):
                continue
            tgt = _assign_target(stmt)
            if tgt != attr:
                continue
            value = stmt.value
            if isinstance(value, cst.Integer):
                try:
                    return int(value.value)
                except ValueError:
                    return default
    return default


def _assign_target(stmt: cst.Assign | cst.AnnAssign) -> str | None:
    if isinstance(stmt, cst.Assign):
        if len(stmt.targets) != 1:
            return None
        tgt = stmt.targets[0].target
    else:
        tgt = stmt.target
    if isinstance(tgt, cst.Name):
        return tgt.value
    return None


def _raw_envelope(reason: str) -> dict:
    return {
        "mode": "raw",
        "form": {
            "class_name": "",
            "name": "",
            "priority": 50,
            "description": "",
            "enabled_hooks": [],
        },
        "execute_body": "",
        "warnings": [{"code": "ast_roundtrip_unsafe", "message": reason}],
    }


def _to_class_name(name: str) -> str:
    parts = name.replace("-", "_").split("_")
    return "".join(p[:1].upper() + p[1:] for p in parts if p) + "Plugin"
