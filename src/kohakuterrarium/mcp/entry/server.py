"""One MCP server as the client connects it."""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.config.mcp_shapes import known_entry
from kohakuterrarium.errors import MCPConfigError
from kohakuterrarium.utils.env_interp import interpolate_env_vars, unset_env_vars

_EXPANDED_FIELDS = ("command", "args", "env", "url", "headers", "cwd")


@dataclass
class MCPServerConfig:
    """Configuration for a single MCP server."""

    name: str
    transport: str = "stdio"  # stdio / sse / streamable_http
    command: str = ""  # For stdio: executable command
    args: list[str] = field(default_factory=list)  # For stdio: command arguments
    env: dict[str, str] = field(default_factory=dict)  # For stdio: env vars
    url: str = ""  # For sse / streamable_http: server URL
    headers: dict[str, str] = field(default_factory=dict)  # For sse / streamable_http
    connect_timeout: float | None = None  # Optional per-server connection timeout
    cwd: str = ""  # For stdio: its folder; "" is the working folder of the creature

    @classmethod
    def from_entry(
        cls, entry: dict[str, Any], *, expand_env: bool = True
    ) -> "MCPServerConfig":
        """Build a config from a registry or ``mcp_servers`` entry.

        Keys that are not connection fields are ignored and ``entry`` is not
        changed. With ``expand_env``, ``${VAR}`` / ``${VAR:default}`` in
        command, args, env, url, headers and cwd are expanded; an unset variable
        without a default raises :class:`MCPConfigError`.
        """
        entry = known_entry(entry)
        name = str(entry.get("name") or "")
        values = {key: entry.get(key) for key in _EXPANDED_FIELDS}
        if expand_env:
            for key in _EXPANDED_FIELDS:
                _require_env_vars(name, key, values[key])
            values = interpolate_env_vars(values)
        return cls(
            name=name,
            transport=str(entry.get("transport") or "stdio"),
            command=str(values["command"] or ""),
            args=[str(a) for a in _shaped(name, "args", values["args"], list)],
            env={
                str(k): str(v)
                for k, v in _shaped(name, "env", values["env"], dict).items()
            },
            url=str(values["url"] or ""),
            headers={
                str(k): str(v)
                for k, v in _shaped(name, "headers", values["headers"], dict).items()
            },
            connect_timeout=_entry_timeout(name, entry.get("connect_timeout")),
            cwd=str(values["cwd"] or ""),
        )


def _require_env_vars(server: str, key: str, value: Any) -> None:
    missing = unset_env_vars(value)
    if not missing:
        return
    if len(missing) == 1:
        subject = f"environment variable {missing[0]} is not set"
    else:
        subject = f"environment variables {', '.join(missing)} are not set"
    raise MCPConfigError(f"{subject} (used in {key} of server {server})")


def _shaped(server: str, key: str, value: Any, kind: type) -> Any:
    if value is None:
        return kind()
    if not isinstance(value, kind):
        noun = "a list" if kind is list else "a mapping"
        raise MCPConfigError(f"{key} of server {server} must be {noun}")
    return value


def _entry_timeout(server: str, value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError) as e:
        raise MCPConfigError(
            f"connect_timeout of server {server} must be a number, got {value!r}"
        ) from e
