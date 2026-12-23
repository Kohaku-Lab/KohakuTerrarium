"""Writes what a form changed into existing source and leaves the rest as it is.

A generator reads the source as a form, compares, and writes only the fields that
differ, so code the form does not show, and values it cannot read, stay untouched.
"""

import keyword

import libcst as cst

from kohakuterrarium.studio.editors.codegen.common import (
    _dedent_body,
    find_class,
    has_method,
    parse,
    replace_class_in_module,
    replace_method_body,
    string_node,
)
from kohakuterrarium.studio.editors.codegen.contract import RoundTripError


def form_edits(read: dict, form: dict) -> dict:
    """The fields of ``form`` that say something else than ``read``."""
    return {k: v for k, v in form.items() if k not in read or v != read[k]}


def same_body(a: str | None, b: str | None) -> bool:
    """Whether two method bodies are the same code."""
    return _dedent_body(a or "").rstrip() == _dedent_body(b or "").rstrip()


def open_class(source: str, read: dict) -> tuple[cst.Module, cst.ClassDef]:
    """The parsed source and the class that ``read``, its form, was read from."""
    tree = parse(source)
    klass = find_class(tree, read["form"].get("class_name") or "")
    if klass is None:
        raise RoundTripError(read["warnings"][-1]["message"])
    return tree, klass


def close_class(
    tree: cst.Module, klass: cst.ClassDef, new_name: str | None
) -> cst.Module:
    """``tree`` with the edited class, renamed if ``new_name`` is given."""
    old = klass.name.value
    tree = replace_class_in_module(tree, old, klass)
    if not new_name or new_name == old:
        return tree
    if not new_name.isidentifier() or keyword.iskeyword(new_name):
        raise RoundTripError(f"{new_name!r} cannot be the name of a class")
    if find_class(tree, new_name) is not None:
        raise RoundTripError(f"there is another class named {new_name}")
    return tree.visit(_Rename(old, new_name))


class _Rename(cst.CSTTransformer):
    """Renames a module-level name wherever the module uses it."""

    def __init__(self, old: str, new: str) -> None:
        super().__init__()
        self.old, self.new = old, new

    def leave_Name(self, original_node, updated_node):
        if updated_node.value != self.old:
            return updated_node
        return updated_node.with_changes(value=self.new)

    def leave_Attribute(self, original_node, updated_node):
        return updated_node.with_changes(attr=original_node.attr)

    def leave_Arg(self, original_node, updated_node):
        return updated_node.with_changes(keyword=original_node.keyword)


def set_method_body(klass: cst.ClassDef, method: str, body: str) -> cst.ClassDef:
    """Write the body of ``method``, which the class has to define."""
    if not has_method(klass, method):
        raise RoundTripError(f"{klass.name.value} has no method {method}")
    return replace_method_body(klass, method, body)


def _is_import(node: cst.CSTNode) -> bool:
    return isinstance(node, cst.SimpleStatementLine) and any(
        isinstance(s, (cst.Import, cst.ImportFrom)) for s in node.body
    )


def _imports(node: cst.CSTNode, name: str) -> bool:
    """Whether the statement binds ``name`` by an import."""
    if not _is_import(node):
        return False
    aliases = [
        a
        for s in node.body
        if isinstance(s, (cst.Import, cst.ImportFrom))
        and not isinstance(s.names, cst.ImportStar)
        for a in s.names
    ]
    return any((a.evaluated_alias or a.evaluated_name) == name for a in aliases)


def ensure_import(tree: cst.Module, module: str, name: str) -> cst.Module:
    """``tree`` importing ``name`` from ``module``, below its other imports."""
    body = list(tree.body)
    if any(_imports(node, name) for node in body):
        return tree
    last = max((i for i, node in enumerate(body) if _is_import(node)), default=None)
    if last is None:
        last = 0 if tree.get_docstring(clean=False) is not None else -1
    body.insert(last + 1, cst.parse_statement(f"from {module} import {name}\n"))
    return tree.with_changes(body=body)


def read_description(tree: cst.Module) -> str:
    """The first line of the module's docstring."""
    return (tree.get_docstring() or "").strip().split("\n")[0]


def write_description(tree: cst.Module, text: str) -> cst.Module:
    """``tree`` whose docstring begins with ``text``; its other lines stay."""
    body, old = list(tree.body), tree.get_docstring()
    rest = (old or "").strip().split("\n")[1:]
    if old is None:
        body.insert(0, cst.SimpleStatementLine(body=[cst.Expr(string_node(text))]))
        return tree.with_changes(body=body)
    literal = string_node("\n".join(["", text, *rest, ""]))
    line = body[0].with_changes(body=[cst.Expr(literal), *body[0].body[1:]])
    return tree.with_changes(body=[line, *body[1:]])
