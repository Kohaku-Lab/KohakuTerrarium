"""Layered configuration loader for ``kt serve`` / ``kt lab-client`` / ``kt-aio``.

Precedence (highest wins):

1. CLI flags (``--port 9002``)              — argparse defaults
2. Environment variables (``KT_HTTP_PORT``) — operator shell / systemd
3. YAML config files (``/etc/kohakuterrarium/host.yaml``) — packaging
4. Built-in defaults (in this module)       — last-resort

A single ``load_layered_config(role, cli_overrides)`` returns the
resolved dict, ready to feed back into the CLI command body.  The
``role`` argument selects which schema applies; the same loader
serves all three deployment commands so the precedence is consistent.

Roles:

- ``"host"``   — ``kt serve start --mode lab-host``
- ``"client"`` — ``kt lab-client``
- ``"all"``    — ``kt-aio``

YAML search order, per role:

- ``/etc/kohakuterrarium/<role>.yaml``        (system-wide)
- ``$KT_CONFIG_DIR/<role>.yaml``              (per-user)
- the path in ``KT_CONFIG_FILE`` env-var, if set (explicit override)

Earlier files are overridden by later files in the search order.
"""

import argparse
import math
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.switches import AUTO_RESUME

logger = get_logger(__name__)

_BUILTIN_DEFAULTS: dict[str, dict[str, Any]] = {
    "host": {
        "http": {"host": "127.0.0.1", "port": 8001},
        "lab": {"bind": "127.0.0.1:8100", "token": ""},
        "home_dir": "",
        "log_level": "INFO",
        "auto_resume": True,
    },
    "client": {
        "host_url": "",
        "host_token": "",
        "client_name": "",
        "home_dir": "",
        "session_dir": "",
        "heartbeat_interval": 5.0,
        "log_level": "",
        # Of a worker whose host comes to it over SSH.
        "ends_without_host_hours": 24.0,
    },
    "all": {
        "http": {"host": "127.0.0.1", "port": 8001},
        "lab": {"bind": "0.0.0.0:8100", "token": ""},
        "client_name": "local-1",
        "home_dir": "",
    },
}


_ENV_MAP: dict[str, dict[str, tuple[str, ...]]] = {
    "host": {
        "KT_HTTP_HOST": ("http", "host"),
        "KT_HTTP_PORT": ("http", "port"),
        "KT_LAB_BIND": ("lab", "bind"),
        "KT_LAB_TOKEN": ("lab", "token"),
        "KT_HOST_TOKEN": ("lab", "token"),
        "KT_CONFIG_DIR": ("home_dir",),
        "KT_LOG_LEVEL": ("log_level",),
        "KT_AUTO_RESUME": ("auto_resume",),
    },
    "client": {
        "KT_HOST_URL": ("host_url",),
        "KT_HOST_TOKEN": ("host_token",),
        "KT_CLIENT_NAME": ("client_name",),
        "KT_CONFIG_DIR": ("home_dir",),
        "KT_SESSION_DIR": ("session_dir",),
        "KT_HEARTBEAT_INTERVAL": ("heartbeat_interval",),
        "KT_LOG_LEVEL": ("log_level",),
        "KT_ENDS_WITHOUT_HOST_HOURS": ("ends_without_host_hours",),
    },
    "all": {
        "KT_HTTP_HOST": ("http", "host"),
        "KT_HTTP_PORT": ("http", "port"),
        "KT_LAB_BIND": ("lab", "bind"),
        "KT_LAB_TOKEN": ("lab", "token"),
        "KT_HOST_TOKEN": ("lab", "token"),
        "KT_CLIENT_NAME": ("client_name",),
        "KT_CONFIG_DIR": ("home_dir",),
    },
}


_INT_KEYS = {("http", "port")}
_FLOAT_KEYS = {("heartbeat_interval",), ("ends_without_host_hours",)}


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Return a NEW dict: ``overlay`` keys win, nested dicts merged."""
    out: dict[str, Any] = {}
    for key, value in base.items():
        out[key] = dict(value) if isinstance(value, dict) else value
    for key, value in overlay.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def _set_nested(d: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    """Set ``d[path[0]][path[1]]…`` to ``value``, creating sub-dicts."""
    cursor = d
    for key in path[:-1]:
        nxt = cursor.get(key)
        if not isinstance(nxt, dict):
            nxt = {}
            cursor[key] = nxt
        cursor = nxt
    cursor[path[-1]] = value


def _coerce(path: tuple[str, ...], value: str) -> Any:
    """Coerce environment values according to their configured paths."""
    if path in _INT_KEYS:
        try:
            return int(value)
        except ValueError:
            pass
    if path in _FLOAT_KEYS:
        try:
            return float(value)
        except ValueError:
            pass
    return value


def _candidate_yaml_paths(
    role: str, environ: Mapping[str, str] = os.environ
) -> list[Path]:
    """Filesystem locations the loader scans, lowest precedence first."""
    out: list[Path] = []
    out.append(Path("/etc/kohakuterrarium") / f"{role}.yaml")
    config_dir = environ.get("KT_CONFIG_DIR")
    if config_dir:
        out.append(Path(config_dir).expanduser() / f"{role}.yaml")
    else:
        out.append(Path("~/.kohakuterrarium").expanduser() / f"{role}.yaml")
    explicit = environ.get("KT_CONFIG_FILE")
    if explicit:
        out.append(Path(explicit).expanduser())
    return out


def _load_yaml_layer(path: Path) -> dict[str, Any]:
    """Read a single YAML file; missing-file / empty-file → ``{}``."""
    if not path.is_file():
        return {}
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"invalid YAML in {path}: {e}") from e
    if not isinstance(data, dict):
        raise ValueError(
            f"top-level YAML in {path} must be a mapping, got {type(data).__name__}"
        )
    return data


def page_host_in_files(role: str, environ: Mapping[str, str]) -> tuple[Path, str]:
    """The file that sets the page's address for a server with ``environ``, and the address."""
    for path in reversed(_candidate_yaml_paths(role, environ)):
        http = _load_yaml_layer(path).get("http")
        if isinstance(http, dict) and http.get("host"):
            return path, str(http["host"])
    return Path(), ""


def _without_wrong_times(layer: dict[str, Any], source: object) -> dict[str, Any]:
    """``layer`` without a time between heartbeats that means nothing; the log names it."""
    value = layer.get("heartbeat_interval")
    try:
        means_something = value is None or 0 < float(value) < math.inf
    except (TypeError, ValueError):
        means_something = False
    if means_something:
        return layer
    logger.warning(
        "heartbeat_interval is no number of seconds above 0 and counts as not set",
        value=str(value),
        source=str(source),
    )
    return {key: one for key, one in layer.items() if key != "heartbeat_interval"}


def _env_overlay(role: str) -> dict[str, Any]:
    """Build a fresh overlay dict from process env per ``_ENV_MAP``."""
    out: dict[str, Any] = {}
    for env_name, path in _ENV_MAP.get(role, {}).items():
        value = os.environ.get(env_name)
        if value is None or value == "":
            continue
        if path == ("auto_resume",):
            value = AUTO_RESUME.read()
            if value is None:
                continue
        _set_nested(out, path, _coerce(path, value))
    return out


def load_layered_config(
    role: str,
    cli_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve the layered config for ``role``.

    Args:
        role: one of ``"host"``, ``"client"``, ``"all"``.
        cli_overrides: optional dict of values to apply last (highest
            precedence). Keys MAY be nested dicts mirroring the schema
            (``{"http": {"port": 9002}}``) or single top-level scalars.

    Returns:
        A dict with the same shape as ``_BUILTIN_DEFAULTS[role]``.
    """
    if role not in _BUILTIN_DEFAULTS:
        raise ValueError(
            f"unknown config role {role!r}; expected one of "
            f"{sorted(_BUILTIN_DEFAULTS)}"
        )

    layered = dict(_BUILTIN_DEFAULTS[role])
    layered = _deep_merge(_BUILTIN_DEFAULTS[role], {})

    for path in _candidate_yaml_paths(role):
        layer = _without_wrong_times(_load_yaml_layer(path), path)
        layered = _deep_merge(layered, layer)

    overlay = _without_wrong_times(_env_overlay(role), "environment")
    layered = _deep_merge(layered, overlay)

    if cli_overrides:
        layered = _deep_merge(layered, cli_overrides)

    return layered


def apply_cli_to_overrides(
    args: argparse.Namespace,
    mapping: dict[str, tuple[str, ...]],
    *,
    skip_falsy: bool = True,
) -> dict[str, Any]:
    """Translate argparse attrs into a nested overrides dict.

    ``mapping`` maps each argparse attribute name to its target nested
    path in the layered config (``"port" → ("http", "port")``).  When
    ``skip_falsy`` is True (the default), empty strings / None / 0 are
    treated as "user did not pass this flag" and skipped, so the YAML
    / env layers stay authoritative.  Pass ``skip_falsy=False`` if 0
    is a meaningful value for some key.
    """
    out: dict[str, Any] = {}
    for attr, path in mapping.items():
        if not hasattr(args, attr):
            continue
        value = getattr(args, attr)
        if skip_falsy and not value:
            continue
        _set_nested(out, path, value)
    return out


__all__ = [
    "load_layered_config",
    "apply_cli_to_overrides",
    "page_host_in_files",
]
