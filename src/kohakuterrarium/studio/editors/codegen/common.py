"""Shared libcst helpers used by per-kind codegen modules.

Provides the shared LibCST parsing, extraction, and replacement operations used
by tool, plugin, trigger, sub-agent, and I/O editors.
"""

import textwrap

import libcst as cst

from kohakuterrarium.studio.editors.codegen.contract import check_python
from kohakuterrarium.studio.editors.codegen.module_class import class_of_module


def parse(source: str) -> cst.Module:
    """Parse Python source into a LibCST module."""
    return cst.parse_module(source)


def find_class(tree: cst.Module, name: str) -> cst.ClassDef | None:
    """Return the named module-level class, or ``None`` when absent."""
    for node in tree.body:
        if isinstance(node, cst.ClassDef) and node.name.value == name:
            return node
    return None


def module_class(tree: cst.Module, kind: str, name: str = "") -> cst.ClassDef | None:
    """The class that is the module; ``name`` when the file has it."""
    return find_class(tree, class_of_module(tree.code, kind, name) or "")


def class_members(klass: cst.ClassDef) -> list[cst.BaseStatement]:
    """The statements of a class body, also of a one-line ``class A: pass``."""
    if isinstance(klass.body, cst.IndentedBlock):
        return list(klass.body.body)
    return [cst.SimpleStatementLine(body=list(klass.body.body))]


def with_members(klass: cst.ClassDef, members: list) -> cst.ClassDef:
    """``klass`` with ``members`` as its body."""
    if isinstance(klass.body, cst.IndentedBlock):
        return klass.with_changes(body=klass.body.with_changes(body=members))
    return klass.with_changes(body=cst.IndentedBlock(body=members))


def _replace_value(
    klass: cst.ClassDef, name: str, value: cst.BaseExpression
) -> tuple[cst.ClassDef, bool]:
    """Set what the property or class attribute ``name`` gives, if there is one."""
    members, found = class_members(klass), False
    for i, node in enumerate(members):
        if isinstance(node, cst.FunctionDef) and node.name.value == name:
            line = cst.SimpleStatementLine(body=[cst.Return(value=value)])
            members[i] = node.with_changes(body=cst.IndentedBlock(body=[line]))
            found = True
        elif isinstance(node, cst.SimpleStatementLine):
            small = [
                (
                    s.with_changes(value=value)
                    if isinstance(s, (cst.Assign, cst.AnnAssign))
                    and _assign_target_name(s) == name
                    else s
                )
                for s in node.body
            ]
            if any(a is not b for a, b in zip(small, node.body)):
                members[i] = node.with_changes(body=small)
                found = True
    return (with_members(klass, members) if found else klass), found


def set_class_value(
    klass: cst.ClassDef, name: str, value: cst.BaseExpression
) -> cst.ClassDef:
    """Set the property or class attribute ``name``; a missing one becomes an
    attribute at the head of the class, below its docstring."""
    klass, found = _replace_value(klass, name, value)
    if found:
        return klass
    members = class_members(klass)
    assign = cst.Assign(targets=[cst.AssignTarget(cst.Name(name))], value=value)
    at = 1 if klass.get_docstring(clean=False) is not None else 0
    members.insert(at, cst.SimpleStatementLine(body=[assign]))
    return with_members(klass, members)


def string_node(value: str) -> cst.SimpleString:
    """A string literal for ``value``."""
    return cst.SimpleString(_py_string_literal(value))


def replace_string_property(klass: cst.ClassDef, prop: str, value: str) -> cst.ClassDef:
    """Replace a string property or equivalent class attribute, where there is one."""
    return _replace_value(klass, prop, string_node(value))[0]


def replace_class_attr_bool(
    klass: cst.ClassDef, attr: str, value: bool
) -> cst.ClassDef:
    """Set or insert a class-level boolean attribute."""
    return set_class_value(klass, attr, cst.Name("True" if value else "False"))


def has_method(klass: cst.ClassDef, method: str) -> bool:
    """Whether the class itself defines ``method``."""
    return any(
        isinstance(node, cst.FunctionDef) and node.name.value == method
        for node in class_members(klass)
    )


def parse_body(source: str, part: str) -> cst.IndentedBlock:
    """A method body from unindented source, its comments included.

    Empty source is ``return None``; source Python cannot parse raises
    ``NotPythonError`` naming ``part``.
    """
    lines = source.split("\n")
    blank = next((i for i, line in enumerate(lines) if line.strip()), 0)
    source = _dedent_body(source)
    check_python(source, part, blank)
    module = cst.parse_module(source)
    body = list(module.body) or [
        cst.SimpleStatementLine(body=[cst.Return(value=cst.Name("None"))])
    ]
    above = [*module.header, *body[0].leading_lines]
    body[0] = body[0].with_changes(leading_lines=above)
    return cst.IndentedBlock(body=body, footer=module.footer)


def replace_method_body(
    klass: cst.ClassDef, method: str, body_source: str
) -> cst.ClassDef:
    """Replace the body of the class's own ``method``; see :func:`parse_body`."""
    body = parse_body(body_source, method)
    return with_members(
        klass,
        [
            (
                node.with_changes(body=body)
                if isinstance(node, cst.FunctionDef) and node.name.value == method
                else node
            )
            for node in class_members(klass)
        ],
    )


def read_property_string(klass: cst.ClassDef, prop: str) -> str | None:
    """Read a literal string property or equivalent class assignment.

    Unsupported expressions and missing values return ``None``.
    """
    # Property-return form takes precedence over the class-attribute fallback.
    for node in klass.body.body:
        if (
            isinstance(node, cst.FunctionDef)
            and node.name.value == prop
            and isinstance(node.body, cst.IndentedBlock)
        ):
            for stmt in node.body.body:
                if isinstance(stmt, cst.SimpleStatementLine):
                    for s in stmt.body:
                        if isinstance(s, cst.Return) and isinstance(
                            s.value, cst.SimpleString
                        ):
                            return s.value.evaluated_value
                        if isinstance(s, cst.Return) and isinstance(
                            s.value, cst.ConcatenatedString
                        ):
                            # Concatenated expressions cannot be safely round-tripped here.
                            return None

    # Fall back to a literal class assignment.
    for node in klass.body.body:
        if isinstance(node, cst.SimpleStatementLine):
            for stmt in node.body:
                if isinstance(stmt, cst.Assign) and len(stmt.targets) == 1:
                    tgt = stmt.targets[0].target
                    if isinstance(tgt, cst.Name) and tgt.value == prop:
                        if isinstance(stmt.value, cst.SimpleString):
                            return stmt.value.evaluated_value
    return None


def read_class_attr_bool(klass: cst.ClassDef, attr: str) -> bool:
    """Read a literal class-level boolean, defaulting to ``False``."""
    for node in klass.body.body:
        if isinstance(node, cst.SimpleStatementLine):
            for stmt in node.body:
                if (
                    isinstance(stmt, (cst.Assign, cst.AnnAssign))
                    and _assign_target_name(stmt) == attr
                ):
                    value = stmt.value if isinstance(stmt, cst.Assign) else stmt.value
                    if isinstance(value, cst.Name):
                        if value.value == "True":
                            return True
                        if value.value == "False":
                            return False
    return False


def read_method_body(klass: cst.ClassDef, method: str) -> str | None:
    """Return a method body's source text, or ``None`` when absent.

    The returned text preserves LibCST formatting and may require caller-side
    dedentation for presentation.
    """
    for node in klass.body.body:
        if (
            isinstance(node, cst.FunctionDef)
            and node.name.value == method
            and isinstance(node.body, cst.IndentedBlock)
        ):
            module = cst.Module(body=node.body.body, footer=node.body.footer)
            return module.code
    return None


def replace_class_in_module(
    tree: cst.Module, class_name: str, new_klass: cst.ClassDef
) -> cst.Module:
    """Return *tree* with the class named *class_name* swapped for *new_klass*."""
    body = tuple(
        new_klass if isinstance(n, cst.ClassDef) and n.name.value == class_name else n
        for n in tree.body
    )
    return tree.with_changes(body=body)


def _assign_target_name(stmt: cst.Assign | cst.AnnAssign) -> str | None:
    if isinstance(stmt, cst.Assign):
        if len(stmt.targets) != 1:
            return None
        tgt = stmt.targets[0].target
    else:
        tgt = stmt.target
    if isinstance(tgt, cst.Name):
        return tgt.value
    return None


def _py_string_literal(value: str) -> str:
    """Quote a string for lossless ``cst.SimpleString`` construction.

    Multiline values use triple quotes to avoid excessive escaping.
    """
    if "\n" in value:
        escaped = value.replace("\\", "\\\\")
        if escaped.endswith('"'):
            escaped = escaped[:-1] + '\\"'
        escaped = escaped.replace('"""', '\\"\\"\\"')
        return f'"""{escaped}"""'
    return repr(value)


def _dedent_body(source: str) -> str:
    """Remove leading blank lines and common indentation for parsing."""
    lines = source.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return ""
    return textwrap.dedent("\n".join(lines))
