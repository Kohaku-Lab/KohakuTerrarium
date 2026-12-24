"""What of a wrong ``kt.ui`` spec can still be drawn.

A wrong component is replaced by a ``LEFT_OUT`` node that says why; its siblings stay. A wrong
layout component keeps its children under that node. The model gets the strict result
(``spec.validate_spec``); this one is for the reader.
"""

import re
from typing import Any

from kohakuterrarium.builtins.kt_ui.components import COMPONENTS, LEFT_OUT
from kohakuterrarium.builtins.kt_ui.expr import template_expressions
from kohakuterrarium.builtins.kt_ui.spec import (
    SpecError,
    ValidatedSpec,
    examine,
)

_NAMED_BY = ("label", "title")
# problems of the block itself, not of one of its components
_OF_BLOCK = re.compile(r"(?!root\b)")
_DECLARED = {"computed.": "let ", "state.": "state "}


def salvage_spec(spec: Any) -> ValidatedSpec:
    """``spec`` with every wrong component replaced; raises ``SpecError`` when nothing of it
    can be drawn."""
    validated, errors, broken = examine(spec)
    if not errors:
        return validated
    root = _kept(validated.spec["root"], "root", broken)
    notes = [
        {"type": LEFT_OUT, "what": _declared(path), "why": message}
        for path, message in errors
        if _OF_BLOCK.match(path)
    ]
    if notes:
        root = {"type": "stack", "gap": "md", "children": [*notes, root]}
    validated.spec = {**_sound(validated.spec), "root": root}
    return validated


def drawable(spec: dict[str, Any]) -> ValidatedSpec | None:
    """What of the spec of an inline block can be drawn, or ``None`` when that is nothing."""
    if "root" not in spec:
        return None
    try:
        return salvage_spec(spec)
    except SpecError:
        return None


def _declared(path: str) -> str:
    for start, word in _DECLARED.items():
        if path.startswith(start):
            return word + path[len(start) :]
    return path


def _sound(spec: dict) -> dict:
    """The block's own entries with the types the drawing expects."""
    out = dict(spec)
    for key in ("state", "computed"):
        if not isinstance(out.get(key, {}), dict):
            out[key] = {}
    computed = out.get("computed") or {}
    out["computed"] = {k: v for k, v in computed.items() if isinstance(v, str)}
    if not isinstance(out.get("title", ""), str):
        out.pop("title")
    return out


def _kept(node: Any, path: str, broken: dict[str, str]) -> Any:
    kind = node.get("type") if isinstance(node, dict) else None
    component = COMPONENTS.get(kind) if isinstance(kind, str) else None
    out = dict(node) if isinstance(node, dict) else {}
    children: list = []
    for key, prop in (component.props if component else {}).items():
        value = out.get(key)
        if prop.kind == "child" and value is not None:
            out[key] = _kept(value, f"{path}.{key}", broken)
        elif prop.kind in ("children", "tabs") and isinstance(value, list):
            children = [
                _kept(child, f"{path}.{key}[{i}]", broken)
                for i, child in enumerate(value)
            ]
            out[key] = children
    why = broken.get(path)
    if why is None:
        return out
    left = {"type": LEFT_OUT, "what": _name(out, kind), "why": why}
    if component is None or component.group != "layout" or not children:
        return left if kind != "tab" else {**_tab(out), "children": [left]}
    if kind == "tab":
        return {**_tab(out), "children": [left, *children]}
    return {"type": "stack", "gap": "md", "children": [left, *children]}


def _tab(node: dict) -> dict:
    """A wrong tab is still one, so the tabs around it keep their places."""
    label = node.get("label")
    return {"type": "tab", "label": label if isinstance(label, str) else "▲"}


def _name(node: dict, kind: Any) -> str:
    """What the reader knows the component by: its type, and its label when it has a plain
    one."""
    shown = str(kind) if kind else "component"
    for key in _NAMED_BY:
        label = node.get(key)
        if isinstance(label, str) and label and not template_expressions(label):
            return f"{shown} {label}"
    return shown


__all__ = ["LEFT_OUT", "drawable", "salvage_spec"]
