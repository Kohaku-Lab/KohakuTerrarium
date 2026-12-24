"""Enforce runtime-configurable file, network, tool, and subprocess policy.

The sandbox remains a plugin: hooks gate known tools and any tool's declared
``path_arguments`` and network use (``url_arguments``, ``network_hosts``,
``network_access``), while runtime services provide the same policy boundary
to subprocess-capable tools and to components that open connections or write
files outside a tool call.
"""

import asyncio
import contextlib
import os
import shlex
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import urlparse

from kohakuterrarium.builtins.plugins.sandbox.confine import (
    ConfinedCommand,
    confine_command,
    confinement_backend,
)
from kohakuterrarium.builtins.plugins.sandbox.roots import workspace_roots
from kohakuterrarium.builtins.tools.files.glob import split_pattern
from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    start_process_tree,
    terminate_process_tree,
)
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
    PluginLockedError,
)
from kohakuterrarium.utils.host_api import ports as host_api_ports
from kohakuterrarium.modules.sandbox.inherit import child_options
from kohakuterrarium.modules.sandbox.parse import parse_profile
from kohakuterrarium.modules.sandbox.presets import WORKSPACE
from kohakuterrarium.modules.sandbox.profile import (
    DEFAULT_DENY_PATHS,
    SYSCALL_LEVELS,
    WITHOUT_EFFECT,
    SandboxProfile,
    current_syscall,
)
from kohakuterrarium.modules.tool.base import resolve_tool_path
from kohakuterrarium.utils.file.path import coerce_fs_path, real_path
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import hide_logins
from kohakuterrarium.utils.switches import SANDBOX_UNLOCK
from kohakuterrarium.utils.tool_names import current_tool_name, current_tool_names

logger = get_logger(__name__)

READ_PATH_ARGS = {
    "read": ["path"],
    "notebook_read": ["path"],
    "grep": ["path"],
    "tree": ["path"],
}

WRITE_PATH_ARGS = {
    "write": ["path"],
    "edit": ["path"],
    "multi_edit": ["path"],
    "notebook_edit": ["path"],
}

NETWORK_URL_ARGS = {
    "web_fetch": ["url"],
}

NETWORK_TOOLS = {"web_search"}

URL_EDGE_CHARS = "".join(map(chr, range(33)))  # C0 controls and space

_CHUNK = 64 * 1024

NETWORK_DENIED = "network access denied"
HOST_API_DENIED = "is a KohakuTerrarium API server on this machine"
DEFAULT_PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443}

UNLOCK_ENV = SANDBOX_UNLOCK.name


class SandboxPlugin(BasePlugin):
    """Enforce a hard sandbox policy through plugin hooks."""

    name = "sandbox"
    description = "Limits which files, hosts and programs the tools reach."
    # Judges the arguments that other plugins leave, before permgate asks about them.
    priority = 90
    inherit_fork_policy = True
    guards_calls = True

    @classmethod
    def option_schema(cls) -> dict[str, dict[str, Any]]:
        return {
            "enabled": {
                "type": "bool",
                "default": True,
                "doc": "Enable sandbox plugin checks and subprocess service.",
            },
            "backend": {
                "type": "enum",
                "values": ["auto", "audit", "off"],
                "default": "auto",
                "doc": "auto = block violations, audit = log only, off = fully disabled.",
            },
            "profile": {
                "type": "enum",
                "values": ["PURE", "READ_ONLY", "WORKSPACE", "NETWORK", "SHELL"],
                "default": "WORKSPACE",
                "doc": "Agent-level sandbox profile. Default WORKSPACE allows network.",
            },
            "fs_read": {
                "type": "enum",
                "values": ["default", "deny", "workspace", "broad"],
                "default": "default",
                "doc": "Override file-read capability.",
            },
            "fs_write": {
                "type": "enum",
                "values": ["default", "deny", "workspace", "broad"],
                "default": "default",
                "doc": "Override file-write capability.",
            },
            "network": {
                "type": "enum",
                "values": ["default", "deny", "allow"],
                "default": "default",
                "doc": "Override network capability for known web/subprocess paths.",
            },
            "syscall": {
                "type": "enum",
                "values": ["default", *SYSCALL_LEVELS],
                "default": "default",
                "doc": (
                    "Which commands run. pure = none, fs = none while file "
                    "writing is denied, shell = every one."
                ),
            },
            "fs_deny": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": "Additional paths denied even when broader FS is allowed.",
            },
            "network_allowlist": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": "Allowed hosts when network is enabled. Empty = unrestricted.",
            },
            "host_api": {
                "type": "enum",
                "values": ["deny", "allow"],
                "default": "deny",
                "doc": (
                    "Reach of the KohakuTerrarium API servers on this machine. "
                    "deny = tools and subprocesses cannot connect to their ports "
                    "(kernel-enforced for subprocesses on macOS only)."
                ),
            },
            "os_enforce": {
                "type": "enum",
                "values": ["auto", "require", "off"],
                "default": "auto",
                "doc": (
                    "Kernel write confinement for subprocesses (macOS sandbox-exec, "
                    "Linux Landlock). "
                    "auto = confine where supported, require = refuse to spawn "
                    "elsewhere, off = policy checks only."
                ),
            },
            "fs_write_allow": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": "Paths writable even inside fs_deny (exceptions you name).",
            },
            "locked": {
                "type": "bool",
                "default": False,
                "doc": (
                    "Refuse runtime disable and option changes. Unlock by "
                    "restarting the server with KT_SANDBOX_ALLOW_UNLOCK=1."
                ),
            },
            "blocked_tools": {
                "type": "list",
                "item_type": "string",
                "default": [],
                "doc": "Tool names blocked before execution.",
            },
        }

    @classmethod
    def current_options(cls, values: dict[str, Any]) -> dict[str, Any]:
        """Leave out the options without effect; ``syscall: any`` is ``shell``."""
        kept = {k: v for k, v in values.items() if k not in WITHOUT_EFFECT}
        if "syscall" in kept:
            kept["syscall"] = current_syscall(kept["syscall"])
        return kept

    def __init__(self, options: dict[str, Any] | None = None, **kwargs: Any) -> None:
        super().__init__()
        opts = {key: spec.get("default") for key, spec in self.option_schema().items()}
        opts.update(self.current_options({**kwargs, **(options or {})}))
        self.options = opts
        self._context: PluginContext | None = None
        self._profile = WORKSPACE
        self._enabled = True
        self._audit = False
        self._blocked_tools: set[str] = set()
        self._network_allowlist: set[str] = set()
        self._network_policy = SandboxNetworkPolicy(self)
        self._write_policy = SandboxWritePolicy(self)
        self.refresh_options()

    async def on_load(self, context: PluginContext) -> None:
        self._context = context

    async def on_unload(self) -> None:
        self._context = None

    def set_options(self, values: dict[str, Any]) -> dict[str, Any]:
        """Apply option overrides unless the plugin is locked against them."""
        values = self.current_options(values or {})
        changes = {k: v for k, v in values.items() if self.options.get(k) != v}
        if changes and self._locked():
            raise PluginLockedError(
                "sandbox is locked; restart the server with "
                f"{UNLOCK_ENV}=1 to change {sorted(changes)}"
            )
        return super().set_options(values)

    def refuses_disable(self) -> bool:
        """A locked sandbox cannot be switched off at runtime."""
        return self._locked()

    def pins_working_dir(self) -> bool:
        """A locked sandbox keeps its workspace root: the working directory."""
        return self._enabled and self._locked()

    def _locked(self) -> bool:
        return bool(self.options.get("locked")) and not SANDBOX_UNLOCK.read(False)

    def options_for_child(
        self, configured: dict[str, Any], working_dir: str, *, active: bool
    ) -> dict[str, Any] | None:
        """This sandbox's options, tightened by what the child's config sets."""
        if not self._enabled:
            return None
        defaults = {
            key: spec.get("default") for key, spec in self.option_schema().items()
        }
        return child_options(
            self.options,
            configured,
            parent_profile=self._profile,
            child_profile=_build_profile(
                {**defaults, **self.current_options(configured)}
            ),
            parent_may_write=lambda path: self.check_write(path) is None,
            parent_dir=str(self._live_cwd()),
            child_dir=working_dir,
        )

    def refuses_child_workspace(self, path: str) -> str | None:
        """A sandbox scoped to its workspace keeps its children inside it."""
        if not self._enabled or self._audit:
            return None
        cwd = self._live_cwd()
        target = _resolve(str(path), cwd)
        for operation in ("write", "read"):
            axis = "fs_write" if operation == "write" else "fs_read"
            if getattr(self._profile, axis) != "workspace":
                continue
            denials = self._path_denials(target, operation, cwd)
            if denials:
                return denials[0][1]
        return None

    def refresh_options(self) -> None:
        """Rebuild policy from runtime-editable plugin options."""
        backend = str(self.options.get("backend") or "auto").lower()
        self._enabled = bool(self.options.get("enabled", True)) and backend != "off"
        self._audit = backend == "audit"
        self._profile = _build_profile(self.options)
        self._blocked_tools = set(
            current_tool_names(self.options.get("blocked_tools") or [])
        )
        self._network_allowlist = {
            str(host).lower() for host in self.options.get("network_allowlist") or []
        }
        self._os_enforce = str(self.options.get("os_enforce") or "auto").lower()
        self._host_api = str(self.options.get("host_api") or "deny").lower()
        self._write_allow = tuple(
            str(p) for p in self.options.get("fs_write_allow") or []
        )

    async def pre_tool_execute(self, args: dict, **kwargs: Any) -> dict | None:
        """Gate known file/network/tool operations before execution."""
        if not self._enabled:
            return None
        tool_name = str(kwargs.get("tool_name") or "")
        context = kwargs.get("context")
        if current_tool_name(tool_name) in self._blocked_tools:
            self._violate("tool", tool_name, f"tool '{tool_name}' is blocked")
        cwd = _context_cwd(context, self._context)
        if tool_name == "glob":
            self._check_glob(args, context, cwd)
        tool = kwargs.get("tool") or self._lookup_tool(tool_name)
        declared = _declared_path_arguments(tool)
        for path in _iter_tool_paths(tool_name, args, cwd, declared):
            self._check_path(tool_name, path.path, path.operation, cwd)
        self._check_network_tool(tool_name, tool, args)
        return None

    def _lookup_tool(self, tool_name: str) -> Any:
        """Find the host agent's tool by name when the hook got no instance."""
        agent = self._context.host_agent if self._context is not None else None
        registry = getattr(agent, "registry", None)
        if registry is None or not tool_name:
            return None
        return registry.get_tool(tool_name)

    def runtime_services(self, context: Any) -> dict[str, Any]:
        """Expose the subprocess runner and the policy services while enabled."""
        if not self._enabled:
            return {}
        return {
            "subprocess_runner": self,
            "network_policy": self._network_policy,
            "write_policy": self._write_policy,
        }

    async def run_subprocess_exec(
        self,
        argv: list[str],
        *,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
        timeout: float | None = None,
        input_data: bytes | None = None,
        max_output_bytes: int | None = None,
        workspace: str | Path | None = None,
    ) -> dict[str, Any]:
        """Validate subprocess policy before delegating execution to the host OS.

        ``workspace`` is the folder whose files the command may write, when it runs
        in another one than that.
        """
        if not self._enabled:
            return await _run_plain_subprocess(
                argv,
                cwd=cwd,
                env=env,
                timeout=timeout,
                input_data=input_data,
                max_output_bytes=max_output_bytes,
            )
        if self._profile.syscall == "pure":
            self._violate("syscall", "spawn", "subprocess execution is denied")
        if self._profile.syscall == "fs" and self._profile.fs_write == "deny":
            self._violate("syscall", "spawn", "read-only subprocess is denied")
        if self._profile.network == "deny" and _argv_may_use_network(argv):
            self._violate("network", " ".join(argv), "network command denied")
        command = self._confine(argv, cwd if workspace is None else workspace)
        try:
            return await _run_plain_subprocess(
                command.argv,
                cwd=cwd,
                env=env,
                timeout=timeout,
                input_data=input_data,
                max_output_bytes=max_output_bytes,
                pass_fds=command.pass_fds,
            )
        except OSError as exc:
            if command.backend is None:
                raise
            raise PluginBlockError(_spawn_failure(command, exc)) from exc
        finally:
            command.close()

    def _confine(self, argv: list[str], folder: str | Path | None) -> ConfinedCommand:
        """Wrap ``argv`` so the kernel enforces the write policy, when it can."""
        if self._audit or self._os_enforce == "off":
            return ConfinedCommand(argv)
        backend = confinement_backend()
        if backend is None:
            if self._os_enforce == "require":
                self._violate(
                    "syscall", "spawn", "kernel sandbox is unavailable on this host"
                )
            return ConfinedCommand(argv)
        workspace = (
            Path(folder).resolve()
            if folder is not None
            else _context_cwd(None, self._context)
        )
        return confine_command(
            argv,
            backend,
            self._profile,
            workspace,
            write_allow=self._write_allow,
            closed_ports=self._closed_ports(),
        )

    def _closed_ports(self) -> tuple[int, ...]:
        """Ports of local API servers this sandbox may not connect to."""
        return () if self.opens_own_servers() else host_api_ports()

    def opens_own_servers(self) -> bool:
        """Whether the servers of this program may be reached."""
        return self._host_api == "allow"

    def _check_glob(self, args: dict[str, Any], context: Any, cwd: Path) -> None:
        """Check the tool's actual base and literal pattern prefix."""
        folder, pattern = split_pattern(
            args.get("path") or ".", str(args.get("pattern", ""))
        )
        base = resolve_tool_path(folder, context)
        self._check_path("glob", base, "read", cwd)
        pattern = pattern.replace("\\", "/")
        if pattern.startswith("/") or PureWindowsPath(pattern).drive:
            self._violate("fs_read", pattern, "glob: pattern must be relative to path")
            return
        prefix: list[str] = []
        wildcard = False
        for part in pattern.split("/"):
            if part == ".." and wildcard:
                self._violate(
                    "fs_read",
                    pattern,
                    "glob: parent traversal after a wildcard is unsupported",
                )
                return
            wildcard = wildcard or any(char in part for char in "*?[")
            if not wildcard:
                prefix.append(part)
        if prefix:
            self._check_path("glob", base.joinpath(*prefix), "read", cwd)

    def _check_path(
        self,
        tool_name: str,
        path: Path,
        operation: str,
        cwd: Path,
    ) -> None:
        for axis, reason in self._path_denials(path, operation, cwd):
            self._violate(axis, str(path), f"{tool_name}: {reason}")

    def _path_denials(
        self, path: Path, operation: str, cwd: Path
    ) -> list[tuple[str, str]]:
        """Every ``(axis, reason)`` the file policy has against ``path``."""
        axis = "fs_write" if operation == "write" else "fs_read"
        level = getattr(self._profile, axis)
        resolved = real_path(path)
        writing = axis == "fs_write"
        if (
            writing
            and level != "deny"
            and self._under(resolved, self._write_allow, cwd)
        ):
            return []
        denials = [
            (axis, "path is denied")
            for denied in self._profile.fs_deny
            if _is_relative_to(resolved, _configured(denied, cwd).resolve())
        ]
        if level == "deny":
            denials.append((axis, f"{axis}=deny"))
        roots = workspace_roots(cwd) if writing else [str(cwd)]
        if level == "workspace" and not self._under(resolved, roots, cwd):
            denials.append((axis, f"path is outside working directory ({cwd})"))
        return denials

    def check_write(self, path: str | Path) -> str | None:
        """Why writing ``path`` is refused, or ``None`` to allow it."""
        if not self._enabled:
            return None
        cwd = self._live_cwd()
        target = _resolve(str(path), cwd)
        denials = self._path_denials(target, "write", cwd)
        if not denials:
            return None
        if self._audit:
            self._check_path("write_policy", target, "write", cwd)
            return None
        return denials[0][1]

    def _live_cwd(self) -> Path:
        """The host agent's current working directory, as its tool calls see it."""
        agent = self._context.host_agent if self._context is not None else None
        workspace = getattr(agent, "workspace", None)
        if workspace is not None:
            return Path(workspace.get()).resolve()
        return _context_cwd(None, self._context)

    @staticmethod
    def _under(resolved: Path, roots: tuple[str, ...] | list[str], cwd: Path) -> bool:
        """Whether ``resolved`` lies under any of ``roots``."""
        return any(
            _is_relative_to(resolved, _configured(r, cwd).resolve()) for r in roots
        )

    def _check_network_tool(
        self, tool_name: str, tool: Any, args: dict[str, Any]
    ) -> None:
        """Check the hosts and URL arguments the name tables and ``tool`` declare."""
        hosts = _declared_names(tool, "network_hosts")
        if not hosts and tool_name in NETWORK_TOOLS:
            hosts = ("duckduckgo.com",)
        for host in dict.fromkeys(host.lower() for host in hosts):
            self._check_network(tool_name, f"https://{host}/")
        url_args = [
            *NETWORK_URL_ARGS.get(tool_name, []),
            *_declared_names(tool, "url_arguments"),
        ]
        for arg_name in dict.fromkeys(url_args):
            for url in _url_values(args.get(arg_name)):
                self._check_network(tool_name, _network_url(url))
        if getattr(tool, "network_access", False):
            if self._profile.network == "deny":
                self._violate("network", tool_name, f"{tool_name}: {NETWORK_DENIED}")

    def _check_network(self, tool_name: str, url: str) -> None:
        if self._profile.network == "deny":
            self._violate("network", url, f"{tool_name}: {NETWORK_DENIED}")
        closed = self._closed_ports()
        if not self._network_allowlist and not closed:
            return
        try:
            parsed = urlparse(url)
            host = parsed.hostname or ""
            port = parsed.port or DEFAULT_PORTS.get(parsed.scheme.lower())
        except ValueError:
            parsed = None
        # Browsers end the host at a backslash; urllib reads past it.
        if parsed is None or "\\" in parsed.netloc:
            if self._network_allowlist:
                self._violate("network", url, f"{tool_name}: unparseable URL")
            return
        reason = self._allowlist_denial(host)
        if reason is None and port in closed:
            reason = f"port {port} {HOST_API_DENIED}"
        if reason is not None:
            self._violate("network", url, f"{tool_name}: {reason}")

    def _allowlist_denial(self, host: str) -> str | None:
        if self._network_allowlist and host not in self._network_allowlist:
            return f"host '{host}' not allowlisted"
        return None

    def check_host(self, host: str, port: int) -> str | None:
        """Why a connection to ``host:port`` is refused, or ``None`` to allow it."""
        if not self._enabled:
            return None
        if self._profile.network == "deny":
            reason: str | None = NETWORK_DENIED
        else:
            reason = self._allowlist_denial(host.strip("[]").lower())
        if reason is None and port in self._closed_ports():
            reason = f"port {port} {HOST_API_DENIED}"
        if reason is None:
            return None
        if self._audit:
            self._violate("network", f"{host}:{port}", f"network_policy: {reason}")
            return None
        return reason

    def network_mode(self) -> str:
        """The network level in force: ``allow`` or ``deny``."""
        return self._profile.network if self._enabled else "allow"

    def judges_hosts(self) -> bool:
        """Whether this policy has a rule about which hosts may be reached."""
        return self._enabled and (
            self._profile.network == "deny" or bool(self._network_allowlist)
        )

    def leaves_commands_free(self) -> bool:
        """Whether this policy is on and yet no system rule holds back a command."""
        if not self._enabled or self._audit or self._os_enforce == "require":
            return False
        return self._os_enforce == "off" or confinement_backend() is None

    def requires_os_confinement(self) -> bool:
        """Whether every spawned process must run under kernel confinement."""
        return self._enabled and not self._audit and self._os_enforce == "require"

    def _violate(self, axis: str, requested: str, message: str) -> None:
        full = f"SandboxViolation[{axis}]: {message} ({hide_logins(requested)})"
        if self._audit:
            logger.warning(full)
            return
        raise PluginBlockError(full)


class SandboxNetworkPolicy:
    """Live network rules of a sandbox plugin, published as ``network_policy``.

    For components that open connections outside the tool hooks, such as a
    filtering proxy or a ``network_access`` tool. The plugin publishes this one
    instance for its life and every access reads its current options, so a
    held instance follows ``set_options``; a plugin-manager disable leaves it
    on the last options. ``check(host, port)`` returns ``None`` to allow or a
    short reason to refuse; in audit mode it logs the violation and allows.
    ``mode`` is the network level in force; ``judges_hosts`` is false while every
    host may be reached; ``opens_own_servers`` is the ``host_api`` option.
    ``requires_os_confinement`` is true while
    ``os_enforce=require`` is enforced: a process launched outside
    ``run_subprocess_exec`` would escape the kernel confinement it demands.
    """

    def __init__(self, plugin: SandboxPlugin) -> None:
        self._plugin = plugin

    def check(self, host: str, port: int) -> str | None:
        return self._plugin.check_host(host, port)

    @property
    def mode(self) -> str:
        return self._plugin.network_mode()

    @property
    def judges_hosts(self) -> bool:
        return self._plugin.judges_hosts()

    @property
    def opens_own_servers(self) -> bool:
        return self._plugin.opens_own_servers()

    @property
    def requires_os_confinement(self) -> bool:
        return self._plugin.requires_os_confinement()


class SandboxWritePolicy:
    """Live file-write rules of a sandbox plugin, published as ``write_policy``.

    For components that write files outside the tool hooks, such as a browser
    saving a download. ``check(path)`` gives the decision a write tool's path
    argument gets, from the current options: ``None`` to allow or a short
    reason to refuse (audit mode logs and allows). A relative path resolves
    against the host agent's current working directory, or the directory the
    plugin was loaded with when the host has no agent. Held like
    ``network_policy``: one instance for the plugin's life.
    """

    def __init__(self, plugin: SandboxPlugin) -> None:
        self._plugin = plugin

    def check(self, path: str | Path) -> str | None:
        return self._plugin.check_write(path)


@dataclass(slots=True)
class _ToolPath:
    path: Path
    operation: str


def _build_profile(options: dict[str, Any]) -> SandboxProfile:
    profile = parse_profile(options.get("profile") or "WORKSPACE")
    updates: dict[str, Any] = {}
    for key in ("fs_read", "fs_write", "network", "syscall"):
        value = options.get(key)
        if value and value != "default":
            updates[key] = value
    deny = list(DEFAULT_DENY_PATHS)
    deny.extend(str(p) for p in options.get("fs_deny") or [])
    updates["fs_deny"] = deny
    return profile.with_overrides(**updates)


def _context_cwd(context: Any, plugin_context: PluginContext | None) -> Path:
    if context is not None and getattr(context, "working_dir", None) is not None:
        return Path(context.working_dir).resolve()
    if plugin_context is not None:
        return Path(plugin_context.working_dir).resolve()
    return Path.cwd().resolve()


def _declared_path_arguments(tool: Any) -> dict[str, str]:
    declared = getattr(tool, "path_arguments", None)
    if not isinstance(declared, dict):
        return {}
    return {
        str(name): "write" if operation == "write" else "read"
        for name, operation in declared.items()
    }


def _declared_names(tool: Any, attribute: str) -> tuple[str, ...]:
    """A tool's declared name tuple, accepting one bare string."""
    declared = getattr(tool, attribute, None)
    if isinstance(declared, str):
        return (declared,)
    if not isinstance(declared, (list, tuple, set, frozenset)):
        return ()
    return tuple(str(name) for name in declared)


def _url_values(value: Any) -> list[str]:
    """The non-empty URLs one argument holds: a URL or a list of URLs."""
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if item]
    return [str(value)] if value else []


def _network_url(value: str) -> str:
    """``value`` trimmed of control characters and spaces, as an http(s) URL."""
    url = value.strip(URL_EDGE_CHARS)
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _iter_tool_paths(
    tool_name: str,
    args: dict[str, Any],
    cwd: Path,
    declared: dict[str, str] | None = None,
) -> list[_ToolPath]:
    checks = {(arg, "read") for arg in READ_PATH_ARGS.get(tool_name, [])}
    checks |= {(arg, "write") for arg in WRITE_PATH_ARGS.get(tool_name, [])}
    checks |= {(arg, op) for arg, op in (declared or {}).items()}
    paths: list[_ToolPath] = []
    for arg_name, operation in sorted(checks):
        paths.extend(_paths_from_value(args.get(arg_name), operation, cwd))
    return paths


def _paths_from_value(value: Any, operation: str, cwd: Path) -> list[_ToolPath]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        out: list[_ToolPath] = []
        for item in value:
            out.extend(_paths_from_value(item, operation, cwd))
        return out
    text = str(value)
    return [_ToolPath(_resolve(text, cwd), operation)]


def _resolve(path: str, cwd: Path) -> Path:
    """``path`` as a tool that is given it would open it."""
    try:
        found = coerce_fs_path(path)
    except ValueError:
        found = Path(path)
    return found if found.is_absolute() else cwd / found


def _configured(path: str, cwd: Path) -> Path:
    """A path of the options, which may name variables."""
    return _resolve(os.path.expandvars(path), cwd)


def _is_relative_to(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False


def _argv_may_use_network(argv: list[str]) -> bool:
    network_bins = {
        "curl",
        "wget",
        "git",
        "pip",
        "pip3",
        "npm",
        "pnpm",
        "yarn",
        "uv",
        "python",
        "python3",
    }
    first = Path(argv[0]).name if argv else ""
    joined = " ".join(shlex.quote(a) for a in argv)
    return first in network_bins or "://" in joined


def _spawn_failure(command: ConfinedCommand, exc: OSError) -> str:
    """The sandbox error for a confined command the OS refused to start."""
    grants = (
        f" with {command.grant_count} write grants"
        if command.grant_count is not None
        else ""
    )
    return (
        f"SandboxError[spawn]: cannot start the {command.backend}-confined "
        f"command{grants}: {exc}"
    )


async def _run_plain_subprocess(
    argv: list[str],
    *,
    cwd: str | Path | None,
    env: dict[str, str] | None,
    timeout: float | None,
    input_data: bytes | None,
    max_output_bytes: int | None,
    pass_fds: tuple[int, ...] = (),
) -> dict[str, Any]:
    """Run a subprocess and return bounded byte streams and timeout state."""
    spawn_kwargs: dict[str, Any] = {"pass_fds": pass_fds} if pass_fds else {}
    process = await start_process_tree(
        *argv,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        stdin=asyncio.subprocess.PIPE if input_data is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        **spawn_kwargs,
    )
    stdout, stderr = bytearray(), bytearray()
    late = False
    try:
        work = _talk(process, input_data, stdout, stderr)
        await asyncio.wait_for(work, timeout=timeout if timeout else None)
    except asyncio.CancelledError:
        await terminate_process_tree(process)
        raise
    except asyncio.TimeoutError:
        await terminate_process_tree(process)
        late = True
    if max_output_bytes and len(stdout) + len(stderr) > max_output_bytes:
        stdout = stdout[:max_output_bytes]
        stderr = stderr[: max(0, max_output_bytes - len(stdout))]
    return {
        "returncode": 124 if late else process.returncode,
        "stdout": bytes(stdout),
        "stderr": bytes(stderr),
        "timed_out": late,
    }


async def _talk(
    process: asyncio.subprocess.Process,
    input_data: bytes | None,
    stdout: bytearray,
    stderr: bytearray,
) -> None:
    """Give the process its input, and take its output until it ends."""

    async def take(stream: asyncio.StreamReader, into: bytearray) -> None:
        while chunk := await stream.read(_CHUNK):
            into += chunk

    async def give() -> None:
        if process.stdin is None:
            return
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            process.stdin.write(input_data or b"")
            await process.stdin.drain()
        process.stdin.close()

    await asyncio.gather(
        give(), take(process.stdout, stdout), take(process.stderr, stderr)
    )
    await process.wait()
