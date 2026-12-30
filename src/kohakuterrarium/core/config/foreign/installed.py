"""Whether a part of a saved config is installed or set up on this computer (blocking)."""

import inspect
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.foreign.parts import (
    MCP,
    MODEL,
    MODEL_OPTIONS,
    SEARCH,
    Part,
    parts_of,
    server_part,
)
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.config.own_imports import FROM_A_FILE
from kohakuterrarium.packages.resolve import (
    package_for_module,
    package_ref,
    resolve_package_path,
)
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.file.look import once
from kohakuterrarium.utils.file.scope import share_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

load_agent_config = deferred("kohakuterrarium.core.config.load:load_agent_config")
pack_agent_config = deferred("kohakuterrarium.core.config.serde:pack_agent_config")
_loading = deferred_module("kohakuterrarium.core.loader")
_load_backends = deferred("kohakuterrarium.llm.profiles.backends:load_backends")
_load_profiles = deferred("kohakuterrarium.llm.profiles.resolve:load_profiles")
_offers_model = deferred("kohakuterrarium.session.search.models.presets:offers_model")


def is_installed(part: Part, entry: Any, folder: str) -> bool:
    """Whether ``part``, made of ``entry``, is here without the saved config.

    ``folder`` is that of the creature: what the config of an installed creature
    says itself is installed with it.
    """
    if part.kind == MCP and part.form in {server_part(one).form for one in _servers()}:
        return True
    if part.kind == SEARCH and part.late:
        return _offers_model(part.name) or part.form in _forms_of_installed(folder)
    if part.kind in (MODEL, SEARCH) and _is_provider(entry):
        return True
    if part.kind == MODEL_OPTIONS and _has_profile_with(entry):
        return True
    if part.module and not part.reaches and _is_installed_code(part, folder):
        return True
    return part.form in _forms_of_installed(folder)


def _servers() -> list[dict[str, Any]]:
    return once("shared MCP servers", load_global_mcp_servers)


def _is_provider(entry: Any) -> bool:
    """Whether the settings have a provider with the address and the key of ``entry``."""
    address = _plain(entry.get("base_url"))
    key = str(entry.get("api_key_env") or "")
    return any(
        address in ("", _plain(one.base_url)) and key in ("", one.api_key_env)
        for one in once("providers", _load_backends).values()
    )


def _has_profile_with(extra: Any) -> bool:
    """Whether the settings have a model that is asked with just ``extra``."""
    found = once("model settings", _load_profiles).values()
    return any(one.extra_body == extra for one in found)


def _plain(address: Any) -> str:
    return str(address or "").strip().rstrip("/")


def _is_installed_code(part: Part, folder: str) -> bool:
    """Whether KT or an installed package has the code of ``part``.

    A plain function counts as foreign: it would be called with whatever a file says.
    """
    module, kind = part.module, "package"
    if module.startswith("@") or Path(module).is_absolute():
        kind = "custom"
        try:
            file = resolve_package_path(module) if module[0] == "@" else Path(module)
        except (FileNotFoundError, ValueError):
            return False
        if share_of(file) or package_ref(file) is None:
            return False
    elif not _is_from_here(module):
        return False
    if not part.called:
        return True
    try:
        loader = _loading.ModuleLoader(Path(folder) if folder else None)
        found = loader.load_class(module, part.called, kind)
    except Exception as exc:
        # What a creature without commands does not get is not the file's to give.
        limited = isinstance(exc, _loading.CodeLeftOutError)
        logger.debug("part not found", module=module, part=part.called, error=str(exc))
        return limited
    if inspect.isroutine(found):
        return False
    return _is_from_here(
        found.__module__ if isinstance(found, type) else type(found).__module__
    )


def _is_from_here(module: str) -> bool:
    """Whether the dotted ``module`` belongs to KT or to an installed package."""
    top = module.split(".", 1)[0]
    if top == "kohakuterrarium" or top.startswith(FROM_A_FILE):
        return True
    return package_for_module(module) is not None


def _forms_of_installed(folder: str) -> frozenset[str]:
    """The parts that the config in ``folder`` has, when that lies in a package."""
    if not folder or share_of(folder):
        return frozenset()

    def read() -> frozenset[str]:
        try:
            if package_ref(Path(folder)) is None:
                return frozenset()
            packed = pack_agent_config(load_agent_config(folder))
            return frozenset(part.form for part in parts_of(packed))
        except Exception as exc:
            logger.debug("config not read", folder=folder, error=str(exc))
            return frozenset()

    return once(("parts of an installed config", folder), read)


__all__ = ["is_installed"]
