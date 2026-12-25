"""Where a plugin steps into the work of a creature, and what it brings along.

``hooks`` names the methods of :class:`BasePlugin` that are called at a moment and that
the plugin defines, in the order of the class; ``brings`` says what it adds: prompt,
tools, subagents, commands, topics or services. A plugin of the shelf is read from its
source, which is not run (requires blocking).
"""

import ast
from importlib.util import find_spec, resolve_name
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.packages.resolve import ensure_module_importable
from kohakuterrarium.studio.editors.codegen.module_class import (
    base_names,
    class_of_module,
    classes_of,
)

_BEGINS = ("on_", "pre_", "post_")
HOOKS = tuple(name for name in vars(BasePlugin) if name.startswith(_BEGINS))
_BRINGS = {
    "get_prompt_content": "prompt",
    "contribute_tools": "tools",
    "contribute_subagents": "subagents",
    "contribute_commands": "commands",
    "contribute_user_commands": "commands",
    "doc_topics": "topics",
    "runtime_services": "services",
}


def _told(defined: set[str]) -> dict[str, list[str]]:
    brings = [what for name, what in _BRINGS.items() if name in defined]
    return {
        "hooks": [name for name in HOOKS if name in defined],
        "brings": list(dict.fromkeys(brings)),
    }


def steps_of(plugin: BasePlugin) -> dict[str, list[str]]:
    """Those of a plugin that is loaded."""
    own = type(plugin)
    names = (*HOOKS, *_BRINGS)
    return _told(
        {
            name
            for name in names
            if getattr(own, name, None) is not getattr(BasePlugin, name)
        }
    )


def steps_in_class(source: str, class_name: str) -> dict[str, list[str]]:
    """Those that the class of a plugin in ``source`` defines itself."""
    name = class_of_module(source, "plugins", class_name)
    klass = next((one for one in classes_of(source) if one.name == name), None)
    return _told(_methods(klass) if klass is not None else set())


def steps_in_source(module: str | None, class_name: str | None) -> dict[str, Any]:
    """Those of a class in an importable module; None for both when it is not found."""
    if module and class_name:
        ensure_module_importable(module)
        defined = _defined(module, class_name, set())
        if defined is not None:
            return _told(defined)
    return {"hooks": None, "brings": None}


def _defined(
    module: str, class_name: str, seen: set[tuple[str, str]]
) -> set[str] | None:
    """What the class and the classes it is made of define, without BasePlugin."""
    if class_name == BasePlugin.__name__ or (module, class_name) in seen:
        return set()
    seen.add((module, class_name))
    source, package = _source(module)
    imported = _imported(source, package)
    klass = next((one for one in classes_of(source) if one.name == class_name), None)
    if klass is None:
        return _defined(*imported[class_name], seen) if class_name in imported else None
    found = _methods(klass)
    for base in base_names(klass):
        found |= _defined(*imported.get(base, (module, base)), seen) or set()
    return found


def _methods(klass: ast.ClassDef) -> set[str]:
    return {
        node.name
        for node in klass.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _source(module: str) -> tuple[str, str]:
    """The text of a module and the package that its relative imports begin at."""
    try:
        spec = find_spec(module)
        if spec is None or not spec.origin:
            return "", ""
        return Path(spec.origin).read_text(encoding="utf-8"), spec.parent or ""
    except (ImportError, OSError, ValueError):
        return "", ""


def _imported(source: str, package: str) -> dict[str, tuple[str, str]]:
    """The module and the name behind each name that ``source`` imports from another."""
    found = {}
    try:
        body = ast.parse(source).body
    except (SyntaxError, ValueError):
        return found
    for node in body:
        if isinstance(node, ast.ImportFrom):
            try:
                place = resolve_name("." * node.level + (node.module or ""), package)
            except ImportError:
                continue
            for one in node.names:
                found[one.asname or one.name] = place, one.name
    return found


__all__ = ["HOOKS", "steps_in_class", "steps_in_source", "steps_of"]
