"""Codegen for ``BaseTool`` subclasses.

Scaffolds tool modules, updates managed properties and ``_execute`` bodies with
LibCST, and extracts form state. Unsupported source shapes fall back to raw mode
instead of risking a lossy rewrite.
"""

import libcst as cst

from kohakuterrarium.studio.editors.codegen.common import (
    class_members,
    first_class,
    has_method,
    parse,
    read_class_attr_bool,
    read_method_body,
    read_property_string,
    replace_class_attr_bool,
    set_class_value,
    string_node,
    with_members,
)
from kohakuterrarium.studio.editors.codegen.edits import (
    close_class,
    ensure_import,
    form_edits,
    open_class,
    same_body,
    set_method_body,
)
from kohakuterrarium.studio.editors.templates import import_block, render
from kohakuterrarium.studio.editors.tool_params import (
    METHOD,
    read_schema,
    rows_to_schema,
    schema_to_rows,
    write_schema,
)

_MODES = ("direct", "background", "stateful")

_TOOL_BASE = "kohakuterrarium.modules.tool.base"

BASE_IMPORTS = [
    "from typing import Any",
    "from kohakuterrarium.modules.tool.base import (\n"
    "    BaseTool,\n"
    "    ExecutionMode,\n"
    "    ToolResult,\n"
    ")",
    "from kohakuterrarium.utils.logging import get_logger",
]


def render_new(form: dict) -> str:
    """Render a new tool from identity, execution metadata, and method body.

    ``imports`` adds module-level import lines; ``parameters`` (a JSON schema,
    else built from the form's ``params`` rows) renders
    ``get_parameters_schema`` so native providers see the arguments.
    """
    name = form.get("name") or form.get("tool_name") or "my_tool"
    class_name = form.get("class_name") or _to_class_name(name)
    ctx = {
        "name": name,
        "tool_name": form.get("tool_name", name),
        "class_name": class_name,
        "description": form.get("description", "TODO: describe this tool"),
        "execution_mode": (form.get("execution_mode") or "direct").lower(),
        "needs_context": bool(form.get("needs_context", False)),
        "parameters": form.get("parameters")
        or rows_to_schema(form.get("params") or []),
        "import_block": import_block(BASE_IMPORTS, form.get("imports")),
        "execute_body": form.get("execute_body") or 'return ToolResult(output="TODO")',
    }
    return render("tool.py.j2", **ctx)


def update_existing(source: str, form: dict, execute_body: str | None) -> str:
    """Write what the form changed into the source, leaving the rest of it.

    Managed: the class name, ``tool_name``, ``description``, ``execution_mode``,
    the ``needs_context`` / ``require_manual_read`` flags, the argument schema
    (``params``, when the source keeps it as a literal) and ``_execute``.
    """
    read = parse_back(source)
    tree, klass = open_class(source, read)
    edits = form_edits(read["form"], form)

    for key in ("tool_name", "description"):
        if key in edits:
            klass = set_class_value(klass, key, string_node(edits[key]))
    mode = str(edits.get("execution_mode") or "").lower()
    if mode in _MODES and mode != read["form"]["execution_mode"]:
        klass = _set_execution_mode(klass, mode)
        tree = ensure_import(tree, _TOOL_BASE, "ExecutionMode")
    for flag in ("needs_context", "require_manual_read"):
        if flag in edits:
            klass = replace_class_attr_bool(klass, flag, bool(edits[flag]))
    if "params" in edits and read_schema(klass)[1]:
        klass = write_schema(klass, rows_to_schema(edits["params"] or []))
        tree = ensure_import(tree, "typing", "Any")
    if execute_body is not None and not same_body(execute_body, read["execute_body"]):
        klass = set_method_body(klass, "_execute", execute_body)

    return close_class(tree, klass, form.get("class_name")).code


def _set_execution_mode(klass: cst.ClassDef, mode: str) -> cst.ClassDef:
    value = f"ExecutionMode.{mode.upper()}"
    if has_method(klass, "execution_mode"):
        return set_class_value(klass, "execution_mode", cst.parse_expression(value))
    method = cst.parse_statement(
        "@property\ndef execution_mode(self) -> ExecutionMode:\n"
        f"    return {value}\n"
    ).with_changes(leading_lines=[cst.EmptyLine(indent=False)])
    members = class_members(klass)
    at = next(
        (i for i, n in enumerate(members) if isinstance(n, cst.FunctionDef)),
        len(members),
    )
    return with_members(klass, [*members[:at], method, *members[at:]])


def parse_back(source: str) -> dict:
    """Extract editable tool state, falling back to raw mode when unsafe.

    The returned envelope includes form values, the execute body, and warnings.
    """
    warnings: list[dict] = []

    try:
        tree = parse(source)
    except Exception as e:
        return _raw_mode_envelope(source, f"parse failed: {e}")

    klass = _pick_tool_class(tree)
    if klass is None:
        return _raw_mode_envelope(source, "no class found")

    tool_name = read_property_string(klass, "tool_name") or ""
    description = read_property_string(klass, "description") or ""
    execution_mode = _read_execution_mode(klass)
    needs_context = read_class_attr_bool(klass, "needs_context")
    require_manual_read = read_class_attr_bool(klass, "require_manual_read")

    schema, params_editable = read_schema(klass)
    if not params_editable:
        warnings.append(
            {
                "code": "params_computed",
                "message": f"{METHOD} computes its schema; edit it in raw mode",
            }
        )

    mode = "simple"
    exec_body = read_method_body(klass, "_execute")
    if exec_body is None:
        mode = "raw"
        warnings.append(
            {
                "code": "execute_not_found",
                "message": "no _execute method found",
            }
        )
        exec_body = ""

    return {
        "mode": mode,
        "form": {
            "class_name": klass.name.value,
            "tool_name": tool_name,
            "description": description,
            "execution_mode": execution_mode or "direct",
            "needs_context": needs_context,
            "require_manual_read": require_manual_read,
            "params": schema_to_rows(schema or {}),
            "params_editable": params_editable,
        },
        "execute_body": exec_body,
        "warnings": warnings,
    }


def _raw_mode_envelope(source: str, reason: str) -> dict:
    return {
        "mode": "raw",
        "form": {
            "class_name": "",
            "tool_name": "",
            "description": "",
            "execution_mode": "direct",
            "needs_context": False,
            "require_manual_read": False,
            "params": [],
            "params_editable": False,
        },
        "execute_body": "",
        "warnings": [{"code": "ast_roundtrip_unsafe", "message": reason}],
    }


def _pick_tool_class(tree: cst.Module) -> cst.ClassDef | None:
    """Return an explicit ``BaseTool`` subclass or the first class fallback."""
    for node in tree.body:
        if isinstance(node, cst.ClassDef) and _has_base(node, "BaseTool"):
            return node
    return first_class(tree)


def _has_base(klass: cst.ClassDef, name: str) -> bool:
    for arg in klass.bases or ():
        v = arg.value
        if isinstance(v, cst.Name) and v.value == name:
            return True
        if (
            isinstance(v, cst.Attribute)
            and isinstance(v.attr, cst.Name)
            and v.attr.value == name
        ):
            return True
    return False


def _read_execution_mode(klass: cst.ClassDef) -> str | None:
    """Read a literal ``ExecutionMode`` member returned by the property."""
    for node in klass.body.body:
        if not (
            isinstance(node, cst.FunctionDef) and node.name.value == "execution_mode"
        ):
            continue
        if not isinstance(node.body, cst.IndentedBlock):
            continue
        for stmt in node.body.body:
            if not isinstance(stmt, cst.SimpleStatementLine):
                continue
            for s in stmt.body:
                if isinstance(s, cst.Return) and isinstance(s.value, cst.Attribute):
                    attr = s.value.attr
                    if isinstance(attr, cst.Name):
                        return attr.value.lower()
    return None


def _to_class_name(name: str) -> str:
    """Convert a module-style name to its tool class name."""
    parts = name.replace("-", "_").split("_")
    return "".join(p[:1].upper() + p[1:] for p in parts if p) + "Tool"
