"""Module introspection for the creature editor's option forms.

Produces parameter descriptors that configuration UIs can render as forms.
Built-in module schemas are curated because their runtime configuration may accept
unstructured extra keys. Custom and package modules are inspected through their
AST, recovering constructor names, annotations, and literal defaults without
executing user code.

Framework-injected parameters such as ``config`` are excluded from the editable
surface.
"""

import ast
import importlib.util
from pathlib import Path

from kohakuterrarium.bootstrap.plugins import load_plugin
from kohakuterrarium.builtins.plugin_catalog import lookup_plugin
from kohakuterrarium.modules.tool.base import DEFAULT_MAX_OUTPUT
from kohakuterrarium.packages.resolve import (
    declared_by,
    ensure_package_importable,
    resolve_package_path,
)
from kohakuterrarium.packages.walk import list_packages
from kohakuterrarium.studio.editors.codegen.module_class import tool_functions
from kohakuterrarium.utils.file.atomic import read_all
from kohakuterrarium.utils.wording.language import with_words

# Framework plumbing is not part of the user-editable constructor surface.
_HIDDEN_PARAMS = {"config", "self"}


def builtin_schema(kind: str) -> dict:
    """Return the curated form schema for a built-in module kind.

    The payload contains parameter descriptors and non-blocking warnings.
    """
    if kind == "tools":
        return {
            "params": [
                {
                    "name": "timeout",
                    "type_hint": "float",
                    "default": 60.0,
                    "required": False,
                    "description": (
                        "Max seconds before the tool is cancelled. "
                        "0 disables the timeout. Left alone, bash and python "
                        "move to the background instead."
                    ),
                },
                {
                    "name": "background_after",
                    "type_hint": "float",
                    "default": 60.0,
                    "required": False,
                    "description": (
                        "Seconds after which bash or python without a timeout "
                        "goes on in the background. 0 = end it after 60 seconds."
                    ),
                },
                {
                    "name": "max_output",
                    "type_hint": "int",
                    "default": int(DEFAULT_MAX_OUTPUT),
                    "required": False,
                    "description": (
                        "Bytes of text an answer may hold; what is cut lies in a "
                        "file the answer names. Left alone, bash and python "
                        "return 32768 bytes: the beginning and the end. "
                        "0 = unlimited."
                    ),
                },
                {
                    "name": "notify_controller_on_background_complete",
                    "type_hint": "bool",
                    "default": True,
                    "required": False,
                    "description": (
                        "Push an event back into the controller loop "
                        "when a backgrounded run of this tool finishes."
                    ),
                },
            ],
            "warnings": [],
        }
    if kind == "subagents":
        return {
            "params": [
                {
                    "name": "max_turns",
                    "type_hint": "int",
                    "default": 0,
                    "required": False,
                    "description": "Max conversation turns (0 = unlimited).",
                },
                {
                    "name": "timeout",
                    "type_hint": "float",
                    "default": 0,
                    "required": False,
                    "description": "Max execution seconds (0 = none).",
                },
                {
                    "name": "can_modify",
                    "type_hint": "bool",
                    "default": False,
                    "required": False,
                    "description": (
                        "Allow this sub-agent to use file-modifying "
                        "tools (write / edit)."
                    ),
                },
            ],
            "warnings": [],
        }
    if kind == "triggers":
        # Universal triggers expose per-trigger setup schemas elsewhere. An empty
        # option schema still allows consumers to render identity fields.
        return {"params": [], "warnings": []}
    return {"params": [], "warnings": []}


def plugin_schema(name: str, module: str | None = None) -> dict | None:
    """The options a plugin of KohakuTerrarium or of a package declares, as ``schema``.

    None when it declares none, when there is no such plugin, or when ``module`` is
    another one (requires blocking).
    """
    entry = lookup_plugin(name) or (declared_by("plugins", name) or ("", None))[1]
    if entry is None or module not in (None, "", entry.get("module")):
        return None
    plugin = load_plugin(name)
    schema = type(plugin).option_schema() if plugin is not None else None
    if not schema:
        return None
    schema = with_words(schema, plugin.option_words)
    return {"params": [], "warnings": [], "schema": schema}


def custom_schema(
    source: str,
    class_name: str | None,
    sidecar_schema: list | None = None,
) -> dict:
    """Extract an editable constructor schema from Python source without imports.

    ``class_name=None`` selects the first top-level class. A sidecar schema replaces
    a lone ``options: dict`` parameter with named option descriptors; richer
    constructors remain authoritative. Parse limitations are returned as warnings
    alongside any parameters that could be recovered.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return {
            "params": [],
            "warnings": [
                {
                    "code": "syntax_error",
                    "message": f"line {e.lineno}: {e.msg}",
                }
            ],
        }

    target: ast.ClassDef | None = None
    if class_name:
        # An explicit class name is authoritative; silently selecting another
        # class would expose the wrong configuration surface.
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                target = node
                break
        if target is None and class_name in tool_functions(source):
            return {"params": [], "warnings": []}
        if target is None:
            return {
                "params": [],
                "warnings": [
                    {
                        "code": "class_not_found",
                        "message": f"class {class_name!r} not found in source",
                    }
                ],
            }
    else:
        # Without an explicit target, only top-level declaration order provides a
        # deterministic selection rule.
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                target = node
                break
        if target is None:
            return {
                "params": [],
                "warnings": [
                    {
                        "code": "class_not_found",
                        "message": "no class found in source",
                    }
                ],
            }

    init: ast.FunctionDef | None = None
    for item in target.body:
        if isinstance(item, ast.FunctionDef) and item.name == "__init__":
            init = item
            break
    if init is None:
        return {"params": [], "warnings": []}

    params, warnings = _extract_init_params(init)

    # A sidecar turns an otherwise opaque options mapping into named form fields.
    if sidecar_schema is not None and _is_options_dict_init(params):
        return {
            "params": [_normalize_sidecar_param(p) for p in sidecar_schema],
            "warnings": warnings,
        }

    return {"params": params, "warnings": warnings}


def _is_options_dict_init(params: list[dict]) -> bool:
    """Return whether a constructor exposes only the conventional options map."""
    if len(params) != 1:
        return False
    p = params[0]
    if p.get("name") != "options":
        return False
    hint = (p.get("type_hint") or "").lower()
    return hint.startswith("dict") or "dict" in hint or hint == "any"


def _normalize_sidecar_param(raw: dict) -> dict:
    """Normalize sidecar fields to the constructor-parameter payload shape."""
    if not isinstance(raw, dict):
        return {
            "name": "",
            "type_hint": "",
            "default": None,
            "required": False,
            "description": "",
        }
    return {
        "name": raw.get("name", ""),
        "type_hint": raw.get("type_hint") or "",
        "default": raw.get("default"),
        "required": bool(raw.get("required")),
        "description": raw.get("description") or "",
    }


def _extract_init_params(
    func: ast.FunctionDef,
) -> tuple[list[dict], list[dict]]:
    args = func.args
    warnings: list[dict] = []

    positional: list[ast.arg] = list(args.args or [])
    if positional and positional[0].arg == "self":
        positional = positional[1:]

    defaults = list(args.defaults or [])
    defaults_start = len(positional) - len(defaults)

    params: list[dict] = []
    for i, arg in enumerate(positional):
        if arg.arg in _HIDDEN_PARAMS:
            continue
        has_default = i >= defaults_start
        default_value = None
        if has_default:
            default_node = defaults[i - defaults_start]
            try:
                default_value = ast.literal_eval(default_node)
            except (ValueError, SyntaxError):
                default_value = None

        type_hint: str | None = None
        if arg.annotation is not None:
            try:
                type_hint = ast.unparse(arg.annotation)
            except Exception:
                type_hint = None

        params.append(
            {
                "name": arg.arg,
                "type_hint": type_hint,
                "default": default_value,
                "required": not has_default,
                "description": "",
            }
        )

    kw_only: list[ast.arg] = list(args.kwonlyargs or [])
    kw_defaults: list = list(args.kw_defaults or [])
    for i, arg in enumerate(kw_only):
        if arg.arg in _HIDDEN_PARAMS:
            continue
        default_node = kw_defaults[i] if i < len(kw_defaults) else None
        has_default = default_node is not None
        default_value = None
        if has_default:
            try:
                default_value = ast.literal_eval(default_node)
            except (ValueError, SyntaxError):
                default_value = None
        type_hint = None
        if arg.annotation is not None:
            try:
                type_hint = ast.unparse(arg.annotation)
            except Exception:
                type_hint = None
        params.append(
            {
                "name": arg.arg,
                "type_hint": type_hint,
                "default": default_value,
                "required": not has_default,
                "description": "",
            }
        )

    if args.vararg or args.kwarg:
        warnings.append(
            {
                "code": "variadic_ignored",
                "message": (
                    "This class accepts *args or **kwargs — only named "
                    "parameters are editable through the form."
                ),
            }
        )

    return params, warnings


def resolve_module_source(workspace_root: Path, module: str) -> str | None:
    """Resolve supported module references to source text without importing code.

    Relative and absolute files, package references, workspace-dotted modules,
    and installed-package dotted modules are supported. Unresolvable or unreadable
    references return ``None``.
    """
    if not module:
        return None

    if module.startswith("@"):
        try:
            p = resolve_package_path(module)
            if p.is_file():
                return read_all(p, encoding="utf-8")
        except Exception:
            return None
        return None

    p = Path(module).expanduser()
    if not p.is_absolute():
        p = (workspace_root / p).resolve()
    if p.suffix == ".py" and p.is_file():
        try:
            return read_all(p, encoding="utf-8")
        except Exception:
            return None

    # Workspace resolution takes precedence over installed modules so local edits
    # describe the configuration surface the workspace will use.
    if not module.endswith(".py"):
        candidate = workspace_root / (module.replace(".", "/") + ".py")
        if candidate.is_file():
            try:
                return read_all(candidate, encoding="utf-8")
            except Exception:
                return None

        # Package roots are not guaranteed to be on ``sys.path`` during catalog
        # inspection, so establish importability before asking for a module spec.
        try:
            for pkg in list_packages():
                ensure_package_importable(pkg["name"])

            spec = importlib.util.find_spec(module)
        except Exception:
            spec = None

        if spec is not None and spec.origin and spec.origin.endswith(".py"):
            try:
                return read_all(Path(spec.origin), encoding="utf-8")
            except Exception:
                return None

    return None
