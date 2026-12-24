"""Which class of a file is the module: the one rule for the form, the check and a copy."""

import ast

_BASES = {
    "tools": "BaseTool",
    "plugins": "BasePlugin",
    "triggers": "BaseTrigger",
    "inputs": "BaseInputModule",
    "outputs": "BaseOutputModule",
}


def classes_of(source: str) -> list[ast.ClassDef]:
    """The module-level classes; none for a file that Python cannot parse."""
    try:
        body = ast.parse(source).body
    except (SyntaxError, ValueError):
        return []
    return [node for node in body if isinstance(node, ast.ClassDef)]


def _bases(klass: ast.ClassDef) -> set[str]:
    return {
        base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")
        for base in klass.bases
    }


def class_of_module(source: str, kind: str, *named: str | None) -> str | None:
    """The class that is the module of ``kind``.

    The first of ``named`` that the file has: what the manifest says. Without one, the
    first class with the base of the kind, else the first that is no other kind of module.
    """
    classes = classes_of(source)
    names = {klass.name for klass in classes}
    for name in named:
        if name in names:
            return name
    base = _BASES.get(kind)
    others = set(_BASES.values()) - {base} if base else set()
    own = [klass for klass in classes if base in _bases(klass)]
    open_ = [klass for klass in classes if not _bases(klass) & others]
    return next((klass.name for klass in [*own, *open_, *classes]), None)


def class_description(source: str, name: str) -> str:
    """The ``description`` that the class ``name`` states as plain text, else ""."""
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


__all__ = ["class_description", "class_of_module", "classes_of"]
