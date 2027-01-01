"""An agent config out of a session file, which somebody else may have written."""

from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.config.mcp_servers import load_global_mcp_servers
from kohakuterrarium.core.config.serde import pack_agent_config, unpack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.packages.resolve import package_ref
from kohakuterrarium.utils.env_interp import KEY_SETTINGS, without_env_vars
from kohakuterrarium.utils.limits import current_limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_Route = tuple[tuple[str, Any], ...]


def saved_agent_config(packed: dict[str, Any]) -> AgentConfig:
    """The config in a session file.

    Under limits it says which key goes to which address only where the installed
    package of the creature says the same, and it asks for no variable but where the
    servers of this machine do.
    """
    if current_limits() is not None:
        packed = _without_routes(packed, _installed_routes(packed.get("agent_path")))
        servers, known = packed.get("mcp_servers"), load_global_mcp_servers()
        if isinstance(servers, list):
            servers = [
                one if one in known else without_env_vars(one) for one in servers
            ]
            packed["mcp_servers"] = servers
    config = unpack_agent_config(packed)
    config.of_session = True
    return config


def _route(block: dict[str, Any]) -> _Route:
    """What ``block`` says of keys and addresses."""
    return tuple(
        (name, block[name]) for name in sorted(KEY_SETTINGS) if block.get(name)
    )


def _routes(value: Any) -> set[_Route]:
    if isinstance(value, dict):
        inner = set().union(*map(_routes, value.values())) if value else set()
        return inner | {_route(value)}
    if isinstance(value, list):
        return set().union(*map(_routes, value)) if value else set()
    return set()


def _installed_routes(agent_path: Any) -> set[_Route]:
    """The routes in the config of an installed package; none for another folder."""
    if not isinstance(agent_path, str) or not agent_path:
        return set()
    try:
        folder = Path(agent_path)
        if package_ref(folder) is None:
            return set()
        return _routes(pack_agent_config(load_agent_config(folder)))
    except Exception as exc:
        logger.warning("Installed config not read", path=agent_path, error=str(exc))
        return set()


def _without_routes(value: Any, known: set[_Route]) -> Any:
    if isinstance(value, dict):
        kept = value
        if _route(value) not in known:
            kept = {k: v for k, v in value.items() if k not in KEY_SETTINGS}
        return {key: _without_routes(one, known) for key, one in kept.items()}
    if isinstance(value, list):
        return [_without_routes(one, known) for one in value]
    return value


__all__ = ["saved_agent_config"]
