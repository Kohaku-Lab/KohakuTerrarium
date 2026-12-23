"""Register and locate tools, loading default implementations on demand.

Deferred loaders register extension tools on a catalog miss. Full discovery
loads every default tool; individual queries load only their implementation.
"""

import importlib
import threading
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Callable, TypeVar

from kohakuterrarium.builtins.tool_manifest import TOOL_MODULES
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.mobile_sandbox import is_mobile_profile

if TYPE_CHECKING:
    from kohakuterrarium.modules.tool.base import BaseTool, ToolConfig

logger = get_logger(__name__)


# Tools intentionally HIDDEN under ``KT_PROFILE=mobile``.  These
# tools have no working implementation on Android even with the
# bundled busybox sandbox — either because the platform doesn't
# provide the substrate (long-lived subprocess workers, kernel
# features), or because the Android SAF model breaks the tool's
# contract (arbitrary path access).
#
# The list is opt-out (not opt-in) so brand-new tools default to
# being available everywhere; only platform-incompatible tools
# need to be marked.  ``bash`` is NOT here because we ship a
# bundled busybox sandbox that makes shell-out workable on Android.
_MOBILE_HIDDEN_TOOLS: frozenset[str] = frozenset({})


def _is_hidden_under_mobile_profile(name: str) -> bool:
    """Cheap predicate used by the lookup / list helpers below.

    Lives at module scope (no inner imports) so the catalog stays
    side-effect-free; the env-var read inside ``is_mobile_profile``
    is the only runtime cost.
    """
    return is_mobile_profile() and name in _MOBILE_HIDDEN_TOOLS


# Names of merged tools that configs and saved sessions may still say: the tool
# each is now, and the arguments the name stood for.
_TOOL_ALIASES: dict[str, tuple[str, dict[str, Any]]] = {
    "group_spawn_child": ("group_add_node", {}),
    **{
        f"group_{action}_node": ("group_control_node", {"action": action})
        for action in ("start", "stop", "pause", "resume", "kill")
    },
}


def canonical_tool_name(name: str) -> str:
    """The name a built-in tool goes by now."""
    return _TOOL_ALIASES.get(name, (name, {}))[0]


def with_former_names(names: Iterable[str]) -> set[str]:
    """``names`` and the former names a call may still use for them."""
    known = set(names)
    former = {old for old, (now, _) in _TOOL_ALIASES.items() if now in known}
    return known | former


def canonical_tool_call(name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """A call by a merged tool's former name as a call of the tool it is now."""
    current, implied = _TOOL_ALIASES.get(name, (name, {}))
    return current, {**args, **implied}


# Global registry of built-in tool classes, populated by @register_builtin
_BUILTIN_TOOLS: dict[str, type["BaseTool"]] = {}

# Deferred loaders: callables that, when invoked, import additional tool
# modules and trigger their @register_builtin decorators. Each loader is
# called at most once (on first catalog miss), then removed.
_DEFERRED_LOADERS: list[Callable[[], None]] = []
_DEFAULT_TOOLS_LOADED = False
_DEFAULT_TOOLS_LOCK = threading.Lock()

T = TypeVar("T", bound="BaseTool")


def register_builtin(name: str) -> Callable[[type[T]], type[T]]:
    """Decorator to register a built-in tool class.

    Usage::

        @register_builtin("bash")
        class BashTool(BaseTool):
            ...
    """

    def decorator(cls: type[T]) -> type[T]:
        target = TOOL_MODULES.get(name)
        if target is not None and cls.__module__ != "kohakuterrarium." + target[0]:
            _load_default_tool(name)
        _BUILTIN_TOOLS[name] = cls
        logger.debug("Registered builtin tool", tool_name=name)
        return cls

    return decorator


def register_deferred_loader(loader: Callable[[], None]) -> None:
    """Register a callable that loads additional tool modules on demand.

    The loader is invoked the first time ``get_builtin_tool`` encounters
    a name not yet in the catalog. After all deferred loaders have fired,
    they are cleared so they never run again.

    Example::

        register_deferred_loader(ensure_terrarium_tools_registered)
    """
    _DEFERRED_LOADERS.append(loader)


def _ensure_default_tools_loaded() -> None:
    global _DEFAULT_TOOLS_LOADED
    if _DEFAULT_TOOLS_LOADED:
        return
    with _DEFAULT_TOOLS_LOCK:
        if _DEFAULT_TOOLS_LOADED:
            return
        for name in TOOL_MODULES:
            _load_default_tool(name)
        _DEFAULT_TOOLS_LOADED = True


def _load_default_tool(name: str) -> None:
    target = TOOL_MODULES.get(name)
    if target is not None:
        module, exported = target
        tool_cls = getattr(
            importlib.import_module("kohakuterrarium." + module), exported
        )
        _BUILTIN_TOOLS.setdefault(name, tool_cls)


def _lookup_tool(name: str) -> type["BaseTool"] | None:
    name = canonical_tool_name(name)
    tool_cls = _BUILTIN_TOOLS.get(name)
    if tool_cls is None:
        _load_default_tool(name)
        _run_deferred_loaders()
        tool_cls = _BUILTIN_TOOLS.get(name)
    return tool_cls


def _run_deferred_loaders() -> None:
    """Invoke and clear all deferred loaders."""
    if not _DEFERRED_LOADERS:
        return
    # Copy + clear before calling to avoid re-entrance
    loaders = list(_DEFERRED_LOADERS)
    _DEFERRED_LOADERS.clear()
    for loader in loaders:
        loader()


def get_builtin_tool(
    name: str, config: "ToolConfig | None" = None
) -> "BaseTool | None":
    """Get an instance of a built-in tool by name.

    On first miss, invokes any registered deferred loaders (which may
    populate the catalog with additional tools) and retries.
    Returns None if still not found after all loaders have run.

    Under ``KT_PROFILE=mobile``, tools listed in
    :data:`_MOBILE_HIDDEN_TOOLS` are unreachable — callers see
    ``None`` exactly as they would for a missing tool, so the LLM
    can't accidentally invoke a platform-broken tool by name.
    """
    if _is_hidden_under_mobile_profile(name):
        return None
    tool_cls = _lookup_tool(name)
    if tool_cls:
        return tool_cls(config=config)
    return None


def list_builtin_tools() -> list[str]:
    """List all registered built-in tool names.

    Under ``KT_PROFILE=mobile`` the listing is filtered through
    :data:`_MOBILE_HIDDEN_TOOLS` so callers (the system-prompt
    aggregator, `kt config tools list`, the frontend's Tools panel)
    see only the catalog that actually works on the device.
    """
    _ensure_default_tools_loaded()
    _run_deferred_loaders()
    if is_mobile_profile() and _MOBILE_HIDDEN_TOOLS:
        return [n for n in _BUILTIN_TOOLS if n not in _MOBILE_HIDDEN_TOOLS]
    return list(_BUILTIN_TOOLS.keys())


def is_builtin_tool(name: str) -> bool:
    """Check if a tool name is a registered built-in.

    Honours ``KT_PROFILE=mobile`` — hidden tools report ``False``
    so existence checks line up with the lookup contract.
    """
    if _is_hidden_under_mobile_profile(name):
        return False
    return _lookup_tool(name) is not None


def list_provider_native_tools() -> list[dict[str, object]]:
    """Return metadata for every registered provider-native tool.

    Used by ``kt config``, the rich CLI, and the frontend settings page
    to render the "which native tools does this backend expose?"
    checkbox list. Each entry carries the canonical tool name, the
    declared ``provider_support`` set, and a one-line description so
    the UI can show "image_gen — Codex-only, generate/edit images".

    Fires deferred loaders first so terrarium-registered tools (and any
    other lazy additions) show up too.
    """
    _ensure_default_tools_loaded()
    _run_deferred_loaders()
    out: list[dict[str, object]] = []
    for name, tool_cls in _BUILTIN_TOOLS.items():
        if not getattr(tool_cls, "is_provider_native", False):
            continue
        support = getattr(tool_cls, "provider_support", frozenset()) or frozenset()
        try:
            instance = tool_cls()
            description = getattr(instance, "description", "") or ""
        except Exception:
            description = ""
        schema_fn = getattr(tool_cls, "provider_native_option_schema", None)
        try:
            option_schema = schema_fn() if callable(schema_fn) else {}
        except Exception:
            option_schema = {}
        out.append(
            {
                "name": name,
                "provider_support": sorted(support),
                "description": description,
                "option_schema": option_schema,
            }
        )
    out.sort(key=lambda entry: entry["name"])
    return out


def list_configurable_tools() -> list[dict]:
    """Return schemas and initial values for configurable built-in tools."""
    _ensure_default_tools_loaded()
    _run_deferred_loaders()
    out = []
    for name, cls in sorted(_BUILTIN_TOOLS.items()):
        native = getattr(cls, "is_provider_native", False)
        schema_method = (
            "provider_native_option_schema" if native else "runtime_option_schema"
        )
        method = getattr(cls, schema_method, None)
        if method is None or method.__qualname__.startswith("BaseTool."):
            continue
        tool = cls()
        schema = getattr(tool, schema_method)()
        if schema:
            out.append(
                {
                    "type": "native_tool" if native else "tool",
                    "name": name,
                    "description": tool.description,
                    "schema": schema,
                    "options": {
                        key: spec.get("default") for key, spec in schema.items()
                    },
                    "enabled": None,
                }
            )
    return out


def get_provider_native_option_schema(name: str) -> dict[str, dict[str, object]]:
    """Return the option schema for a single provider-native tool.

    Returns an empty dict if the tool is unknown or not provider-native.
    Used by the bootstrap merge step and the slash-command/CLI/TUI
    flows when they need to validate or render a single tool's form.
    """
    tool_cls = _lookup_tool(name)
    if tool_cls is None or not getattr(tool_cls, "is_provider_native", False):
        return {}
    schema_fn = getattr(tool_cls, "provider_native_option_schema", None)
    if not callable(schema_fn):
        return {}
    try:
        return schema_fn() or {}
    except Exception:
        return {}
