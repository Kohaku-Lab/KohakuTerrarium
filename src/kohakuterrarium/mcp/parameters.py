"""The parameters of a tool as lines of text, made from its JSON schema."""

import json
from collections.abc import Iterator
from typing import Any

# How deep the fields of nested objects are shown.
_DEPTH = 4
_MARKS = (
    ("minimum", ">= {}"),
    ("maximum", "<= {}"),
    ("minLength", "at least {} characters"),
    ("maxLength", "at most {} characters"),
    ("minItems", "at least {} items"),
    ("maxItems", "at most {} items"),
    ("pattern", "matches {}"),
    ("format", "{}"),
)


def parameter_lines(schema: Any, *, one_line: bool = False) -> list[str]:
    """Each parameter with its type, choices and default, nested fields below it.

    With ``one_line`` a description stands behind its parameter, else on the next line.
    """
    schema = schema if isinstance(schema, dict) else {}
    return list(_fields(schema, schema, one_line, 1))


def _fields(
    schema: dict[str, Any], root: dict[str, Any], one_line: bool, depth: int
) -> Iterator[str]:
    fields = schema.get("properties")
    required = schema.get("required")
    required = required if isinstance(required, list) else []
    space = "  " * depth
    for name, field in (fields if isinstance(fields, dict) else {}).items():
        field = _resolved(field, root)
        needed = " (required)" if name in required else ""
        line = f"{space}- {name}: {_type(field, root)}{needed}{_marks(field)}"
        about = str(field.get("description") or "")
        if about and one_line:
            line, about = f"{line} - {about}", ""
        yield line
        if about:
            yield f"{space}    {about}"
        if depth < _DEPTH:
            for inner in _objects(field, root):
                yield from _fields(inner, root, one_line, depth + 1)


def _resolved(field: Any, root: dict[str, Any]) -> dict[str, Any]:
    """``field`` with the definition its ``$ref`` names."""
    field = field if isinstance(field, dict) else {}
    reference = field.get("$ref")
    if not isinstance(reference, str) or not reference.startswith("#/"):
        return field
    found: Any = root
    for step in reference[2:].split("/"):
        found = found.get(step) if isinstance(found, dict) else None
    own = {key: value for key, value in field.items() if key != "$ref"}
    return {**found, **own} if isinstance(found, dict) else own


def _choices(field: dict[str, Any], root: dict[str, Any]) -> list[dict[str, Any]]:
    """The alternatives of ``anyOf`` / ``oneOf`` without null; empty without them."""
    several = field.get("anyOf") or field.get("oneOf")
    several = several if isinstance(several, list) else []
    known = [_resolved(one, root) for one in several]
    return [one for one in known if one.get("type") != "null"]


def _objects(field: dict[str, Any], root: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The schemas whose fields belong under ``field``: its own, or of its items."""
    for one in _choices(field, root) or [field]:
        if one.get("type") == "array" or "items" in one:
            one = _resolved(one.get("items"), root)
        if one.get("properties"):
            yield one


def _type(field: dict[str, Any], root: dict[str, Any]) -> str:
    if choices := _choices(field, root):
        return " or ".join(dict.fromkeys(_type(one, root) for one in choices))
    if "const" in field:
        return _json(field["const"])
    if isinstance(field.get("enum"), list):
        return "one of " + ", ".join(map(_json, field["enum"]))
    kind = field.get("type")
    if isinstance(kind, list):
        return " or ".join(str(one) for one in kind if one != "null")
    if kind == "array" or "items" in field:
        items = _resolved(field.get("items"), root)
        return f"array of {_type(items, root)}" if items else "array"
    return str(kind or ("object" if field.get("properties") else "any"))


def _marks(field: dict[str, Any]) -> str:
    marks = [f"default {_json(field['default'])}"] if _has_default(field) else []
    marks += [said.format(field[key]) for key, said in _MARKS if key in field]
    return f" [{', '.join(marks)}]" if marks else ""


def _has_default(field: dict[str, Any]) -> bool:
    return field.get("default") is not None


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


__all__ = ["parameter_lines"]
