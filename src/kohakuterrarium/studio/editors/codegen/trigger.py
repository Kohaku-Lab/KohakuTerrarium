"""Codegen for ``BaseTrigger`` subclasses.

Round-tripping selects the trigger subclass, replaces the required
``wait_for_trigger`` body, and updates the managed class metadata.
"""

import libcst as cst

from kohakuterrarium.studio.editors.codegen.common import (
    first_class,
    parse,
    read_class_attr_bool,
    read_method_body,
    replace_class_attr_bool,
    set_class_value,
    string_node,
)
from kohakuterrarium.studio.editors.codegen.edits import (
    close_class,
    form_edits,
    open_class,
    same_body,
    set_method_body,
)
from kohakuterrarium.studio.editors.templates import import_block, render

_BASE_IMPORTS = [
    "from kohakuterrarium.core.events import TriggerEvent",
    "from kohakuterrarium.modules.trigger.base import BaseTrigger",
]


def render_new(form: dict) -> str:
    name = form.get("name", "my_trigger")
    class_name = form.get("class_name") or _to_class_name(name)
    universal = bool(form.get("universal", False))
    base = [*_BASE_IMPORTS, *(["from typing import ClassVar"] if universal else [])]
    return render(
        "trigger.py.j2",
        class_name=class_name,
        name=name,
        description=form.get("description", ""),
        universal=universal,
        setup_tool_name=form.get("setup_tool_name", ""),
        setup_description=form.get("setup_description", ""),
        wait_for_trigger_body=form.get("wait_for_trigger_body") or "return None",
        import_block=import_block(base, form.get("imports")),
    )


def update_existing(source: str, form: dict, execute_body: str | None) -> str:
    """Write what the form changed into the source, leaving the rest of it.

    ``wait_for_trigger_body`` of the form stands in for a missing ``execute_body``.
    """
    read = parse_back(source)
    tree, klass = open_class(source, read)
    edits = form_edits(read["form"], form)

    for key in ("setup_description", "setup_tool_name"):
        if key in edits:
            klass = set_class_value(klass, key, string_node(str(edits[key])))
    if "universal" in edits:
        klass = replace_class_attr_bool(klass, "universal", bool(edits["universal"]))
    body = execute_body or form.get("wait_for_trigger_body", execute_body)
    if body is not None and not same_body(body, read["execute_body"]):
        klass = set_method_body(klass, "wait_for_trigger", body)

    return close_class(tree, klass, form.get("class_name")).code


def parse_back(source: str) -> dict:
    try:
        tree = parse(source)
    except Exception as e:
        return _raw_envelope(f"parse failed: {e}")

    klass = _pick_trigger_class(tree)
    if klass is None:
        return _raw_envelope("no BaseTrigger subclass found")

    wait_body = read_method_body(klass, "wait_for_trigger")
    warnings: list[dict] = []
    if wait_body is None:
        warnings.append(
            {
                "code": "wait_for_trigger_not_found",
                "message": "no wait_for_trigger method found",
            }
        )

    return {
        "mode": "simple" if wait_body else "raw",
        "form": {
            "class_name": klass.name.value,
            "universal": read_class_attr_bool(klass, "universal"),
            "setup_tool_name": _read_str_classvar(klass, "setup_tool_name") or "",
            "setup_description": _read_str_classvar(klass, "setup_description") or "",
        },
        "execute_body": wait_body or "",
        "warnings": warnings,
    }


def _pick_trigger_class(tree: cst.Module) -> cst.ClassDef | None:
    for node in tree.body:
        if isinstance(node, cst.ClassDef):
            for b in node.bases or ():
                v = b.value
                if isinstance(v, cst.Name) and v.value == "BaseTrigger":
                    return node
                if (
                    isinstance(v, cst.Attribute)
                    and isinstance(v.attr, cst.Name)
                    and v.attr.value == "BaseTrigger"
                ):
                    return node
    return first_class(tree)


def _read_str_classvar(klass: cst.ClassDef, attr: str) -> str | None:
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
            if isinstance(value, cst.SimpleString):
                try:
                    return value.evaluated_value
                except Exception:
                    pass
    return None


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
            "universal": False,
            "setup_tool_name": "",
            "setup_description": "",
        },
        "execute_body": "",
        "warnings": [{"code": "ast_roundtrip_unsafe", "message": reason}],
    }


def _to_class_name(name: str) -> str:
    parts = name.replace("-", "_").split("_")
    return "".join(p[:1].upper() + p[1:] for p in parts if p) + "Trigger"
