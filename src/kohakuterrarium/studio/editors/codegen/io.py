"""Codegen for input / output modules.

Input and output modules expose a small editable surface: class identity and the
body of one protocol method. LibCST updates the canonical method while preserving
other source; unsupported shapes fall back to raw mode.
"""

from kohakuterrarium.studio.editors.codegen.common import (
    module_class,
    parse,
    read_method_body,
)
from kohakuterrarium.studio.editors.codegen.edits import (
    close_class,
    form_edits,
    open_class,
    read_description,
    same_body,
    set_method_body,
    write_description,
)
from kohakuterrarium.studio.editors.templates import import_block, render

_BASE_IMPORTS = {
    "input": [
        "from typing import Any",
        "from kohakuterrarium.core.events import TriggerEvent",
        "from kohakuterrarium.modules.input.base import BaseInputModule",
    ],
    "output": [
        "from typing import Any",
        "from kohakuterrarium.modules.output.base import BaseOutputModule",
    ],
}


# The protocol methods, then the names older scaffolds gave them.
_METHODS = ("get_input", "write", "read_input", "write_output")


def render_new(form: dict) -> str:
    kind = "output" if form.get("kind") == "output" else "input"
    name = form.get("name", f"my_{kind}")
    class_name = form.get("class_name") or _to_class_name(name, kind)
    return render(
        f"{kind}.py.j2",
        class_name=class_name,
        name=name,
        description=form.get("description", f"TODO: describe this {kind}"),
        body=form.get("body") or "raise NotImplementedError",
        import_block=import_block(_BASE_IMPORTS[kind], form.get("imports")),
    )


def update_existing(
    source: str, form: dict, execute_body: str | None, class_name: str = ""
) -> str:
    """Write what the form changed into the source, leaving the rest of it.

    ``body`` of the form stands in for a missing ``execute_body``.
    """
    read = parse_back(source, class_name=class_name)
    tree, klass = open_class(source, read)
    edits = form_edits(read["form"], form)

    body = execute_body or form.get("body", execute_body)
    if body is not None and not same_body(body, read["execute_body"]):
        klass = set_method_body(klass, read["form"]["method_name"], body)
    tree = close_class(tree, klass, form.get("class_name"))
    if "description" in edits:
        tree = write_description(tree, str(edits["description"] or ""))
    return tree.code


def parse_back(source: str, class_name: str = "") -> dict:
    try:
        tree = parse(source)
    except Exception as e:
        return _raw_envelope(f"parse failed: {e}")

    klass = module_class(tree, "", class_name)
    if klass is None:
        return _raw_envelope("no class found")

    body = None
    method_name = ""
    for candidate in _METHODS:
        b = read_method_body(klass, candidate)
        if b is not None:
            body = b
            method_name = candidate
            break

    if body is None:
        return _raw_envelope("no get_input or write method found")

    return {
        "mode": "simple",
        "form": {
            "class_name": klass.name.value,
            "description": read_description(tree),
            "method_name": method_name,
        },
        "execute_body": body,
        "warnings": [],
    }


def _to_class_name(name: str, kind: str) -> str:
    parts = name.replace("-", "_").split("_")
    suffix = "Input" if kind == "input" else "Output"
    return "".join(p[:1].upper() + p[1:] for p in parts if p) + suffix


def _raw_envelope(reason: str) -> dict:
    return {
        "mode": "raw",
        "form": {"class_name": "", "description": ""},
        "execute_body": "",
        "warnings": [{"code": "ast_roundtrip_unsafe", "message": reason}],
    }
