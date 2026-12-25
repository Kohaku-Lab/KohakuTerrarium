"""Which class of a file is the module: the one rule for the form, the check and a copy.

A function with ``@kohakuterrarium.tool`` above it stands for a class too.
"""

import ast
from collections.abc import Iterable
from typing import Any

_BASES = {
    "tools": "BaseTool",
    "plugins": "BasePlugin",
    "triggers": "BaseTrigger",
    "inputs": "BaseInputModule",
    "outputs": "BaseOutputModule",
}


def _body(source: str) -> list[ast.stmt]:
    try:
        return ast.parse(source).body
    except (SyntaxError, ValueError):
        return []


def classes_of(source: str) -> list[ast.ClassDef]:
    """The module-level classes; none for a file that Python cannot parse."""
    return [node for node in _body(source) if isinstance(node, ast.ClassDef)]


def _name(node: ast.expr) -> str:
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def tool_functions(source: str) -> list[str]:
    """The module-level functions that ``@tool`` or ``@kohakuterrarium.tool`` makes tools."""
    return [
        node.name
        for node in _body(source)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(
            _name(one.func if isinstance(one, ast.Call) else one) == "tool"
            for one in node.decorator_list
        )
    ]


def loadable_names(source: str) -> set[str]:
    """What ``class`` of a config or manifest can name in this file."""
    return {klass.name for klass in classes_of(source)} | set(tool_functions(source))


def base_names(klass: ast.ClassDef) -> set[str]:
    """What the classes are called that ``klass`` is made of."""
    return {_name(base) for base in klass.bases}


def class_of_module(source: str, kind: str, *named: str | None) -> str | None:
    """The class that is the module of ``kind``.

    The first of ``named`` that the file has: what the manifest says. Without one, the
    first class with the base of the kind, else a function made a tool, else the first
    class that is no other kind of module.
    """
    classes = classes_of(source)
    functions = tool_functions(source) if kind == "tools" else []
    names = {klass.name for klass in classes} | set(functions)
    for name in named:
        if name in names:
            return name
    base = _BASES.get(kind)
    others = set(_BASES.values()) - {base} if base else set()
    own = [klass for klass in classes if base in base_names(klass)]
    open_ = [klass for klass in classes if not base_names(klass) & others]
    found = [one.name for one in own] + functions
    found += [one.name for one in [*open_, *classes]]
    return found[0] if found else None


def class_description(source: str, name: str) -> str:
    """What the class or tool function ``name`` says of itself as plain text, else ""."""
    for node in _body(source):
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == name
        ):
            return (ast.get_docstring(node) or "").split("\n\n")[0].replace("\n", " ")
    klass = next((one for one in classes_of(source) if one.name == name), None)
    for node in klass.body if klass else []:
        match node:
            case (
                ast.Assign(targets=[ast.Name(id="description")], value=value)
                | ast.AnnAssign(target=ast.Name(id="description"), value=value)
                | ast.FunctionDef(
                    name="description", body=[*_, ast.Return(value=value)]
                )
            ):
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    return value.value
    return ""


def module_description(source: str, name: str = "") -> str:
    """What a file says the tool, plugin or sub-agent in it is for, else ""."""
    body = _body(source)
    first = (ast.get_docstring(ast.Module(body, [])) or "").split("\n")[0].strip()
    return class_description(source, name) or _configured(body) or first


def _configured(body: list[ast.stmt]) -> str:
    """The ``description`` of the first sub-agent config in the file."""
    for node in body:
        match node:
            case ast.Assign(value=ast.Call() as call) | ast.AnnAssign(
                value=ast.Call() as call
            ) if (_name(call.func) == "SubAgentConfig"):
                for given in call.keywords:
                    if given.arg == "description" and isinstance(
                        given.value, ast.Constant
                    ):
                        return str(given.value.value or "")
    return ""


def class_constants(source: str, name: str, wanted: Iterable[str]) -> dict[str, Any]:
    """The ``wanted`` attributes that the class ``name`` itself sets to a constant."""
    klass = next((one for one in classes_of(source) if one.name == name), None)
    found = {}
    for node in klass.body if klass else []:
        match node:
            case ast.Assign(
                targets=[ast.Name(id=key)], value=ast.Constant(value=value)
            ) | ast.AnnAssign(
                target=ast.Name(id=key), value=ast.Constant(value=value)
            ) if (
                key in wanted
            ):
                found[key] = value
    return found


__all__ = [
    "base_names",
    "class_constants",
    "class_description",
    "class_of_module",
    "classes_of",
    "module_description",
    "loadable_names",
    "tool_functions",
]
