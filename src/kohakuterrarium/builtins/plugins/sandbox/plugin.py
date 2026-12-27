"""Enforce runtime-configurable file, network, tool, and subprocess policy.

The sandbox remains a plugin: hooks gate known tools and what any tool declares
(``path_arguments``, ``url_arguments``, ``network_hosts``, ``network_access`` and
``touches``), while runtime services provide the same policy boundary to
subprocess-capable tools and to components that open connections, write files or
start programs outside a tool call.
"""

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import urlparse

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import GuardFailedError
from kohakuterrarium.builtins.plugins.sandbox.confine import (
    ConfinedCommand,
    confine_command,
    confinement_backend,
)
from kohakuterrarium.builtins.plugins.sandbox.failing import (
    SERVICE,
    refuses_when_it_fails,
)
from kohakuterrarium.builtins.plugins.sandbox.holding import gaps_of, limits_of_folder
from kohakuterrarium.builtins.plugins.sandbox.policies import (
    SandboxNetworkPolicy,
    SandboxWritePolicy,
)
from kohakuterrarium.builtins.plugins.sandbox.roots import denied_paths, workspace_roots
from kohakuterrarium.builtins.plugins.sandbox.running import (
    may_use_network,
    run_plain_subprocess as _run_plain_subprocess,
    spawn_failure,
)
from kohakuterrarium.builtins.tools.files.glob import split_pattern
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
    PluginLockedError,
)
from kohakuterrarium.modules.sandbox.inherit import child_options, is_wider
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
from kohakuterrarium.utils.network.host_api import ports as host_api_ports
from kohakuterrarium.utils.file.path import coerce_fs_path, real_path
from kohakuterrarium.utils.file.walk import without_braces
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.policies import (
    HOST_API_DENIED,
    NETWORK_DENIED,
    NOT_LISTED,
    FolderLimits,
    host_switched_at,
    switched_at,
)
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

# The commands of an agent outside, which its own program runs.
COMMAND_ARGS = {"bash": "command"}

DEFAULT_PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443}

UNLOCK_ENV = SANDBOX_UNLOCK.name
NO_KERNEL_RULE = "kernel sandbox is unavailable on this host"


class SandboxPlugin(BasePlugin):
    """Enforce a hard sandbox policy through plugin hooks."""

    name = "sandbox"
    description = "Limits which files, hosts and programs the tools reach."
    # Judges the arguments that other plugins leave, before permgate asks about them.
    priority = 90
    inherit_fork_policy = True
    guards_calls = True

    @property
    def refuses_unchecked(self) -> bool:
        """Whether a call is refused that this sandbox failed to check."""
        return self._enabled and not self._audit

    @property
    def holds(self) -> bool:
        """Whether it is switched on."""
        return self._enabled

    # The rules of the creature hold for its sub-agents as they are at each call.
    copied_to_subagents = False
    joins_services = True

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
        self._joined: SandboxPlugin | None = None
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

    def lets_more_through(self, options: dict[str, Any]) -> bool:
        """Whether this sandbox would hold back less with ``options``."""
        return self._enabled and is_wider(
            self.options,
            options,
            now_profile=self._profile,
            then_profile=_build_profile(options),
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
        self.fault = None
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
        self._require_whole()
        tool_name = str(kwargs.get("tool_name") or "")
        context = kwargs.get("context")
        if current_tool_name(tool_name) in self._blocked_tools:
            self._violate("tool", tool_name, f"tool '{tool_name}' is blocked")
        tool = kwargs.get("tool") or self._lookup_tool(tool_name)
        hands = hands_of(context)
        if hands is not None:
            # Files and commands of another computer are checked there.
            if hands.runs(tool) != "there":
                self._check_network_tool(tool_name, tool, args)
            return None
        cwd = _context_cwd(context, self._context)
        if tool_name == "glob":
            self._check_glob(args, context, cwd)
        declared = _declared_path_arguments(tool)
        for path in _iter_tool_paths(tool_name, args, cwd, declared):
            self._check_path(tool_name, path.path, path.operation, cwd)
        self._check_network_tool(tool_name, tool, args)
        self._check_touches(tool_name, tool, args, context, cwd)
        if kwargs.get("harness") and tool_name in COMMAND_ARGS:
            text = str(args.get(COMMAND_ARGS[tool_name]) or "")
            self._judge_command([tool_name, "-c", text], held=False)
        return None

    def _check_touches(
        self, tool_name: str, tool: Any, args: dict, context: Any, cwd: Path
    ) -> None:
        """Hold what a call says it reaches to the rules of the built-in tools."""
        touches = getattr(tool, "touches", None)
        for kind, what in (touches(args, context) or ()) if callable(touches) else ():
            match kind:
                case "read" | "write":
                    self._check_path(tool_name, _resolve(str(what), cwd), kind, cwd)
                case "url":
                    self._check_network(tool_name, _network_url(str(what)))
                case "command":
                    held = confinement_backend() is not None
                    self._judge_command(list(what), held=held)
                case "program":
                    self._judge_command(list(what))
                case _:
                    raise ValueError(f"{tool_name}: touches() has no kind {kind!r}")

    def _lookup_tool(self, tool_name: str) -> Any:
        """Find the host agent's tool by name when the hook got no instance."""
        agent = self._context.host_agent if self._context is not None else None
        registry = getattr(agent, "registry", None)
        if registry is None or not tool_name:
            return None
        return registry.get_tool(tool_name)

    def runtime_services(self, context: Any) -> dict[str, Any]:
        """Expose the subprocess runner and the policy services while enabled.

        In a sub-agent whose creature has a sandbox too, those of both together.
        """
        if not self._enabled:
            return {}
        try:
            return self._services(context)
        except Exception as exc:
            if not self.refuses_unchecked:
                raise
            return self._refusing(exc)._services(None)

    def _refusing(self, error: Exception) -> "SandboxPlugin":
        """A sandbox that refuses everything, for this one that failed with ``error``."""
        guard = SandboxPlugin()
        guard.fault, guard.report_failure = error, self.report_failure
        return guard

    def _services(self, context: Any) -> dict[str, Any]:
        around = getattr(context, "runtime_services", None) or {}
        outer = around.get("subprocess_runner")
        if outer is self._joined and outer is not None:
            return outer._services(None)
        if isinstance(outer, SandboxPlugin) and outer is not self:
            return self._joined_services(outer, context)
        return {
            "subprocess_runner": self,
            "network_policy": self._network_policy,
            "write_policy": self._write_policy,
        }

    def _joined_services(self, outer: "SandboxPlugin", context: Any) -> dict[str, Any]:
        """The services of a sandbox that holds to the tighter of both on every axis."""
        if self._audit:
            return {}
        if outer._audit:
            return self._services(None)
        folder = str(_context_cwd(context, self._context))
        options = outer.options_for_child(self.options, folder, active=True)
        if self._joined is None or self._joined.options != options:
            self._joined = SandboxPlugin(options)
        self._joined._context = outer._context
        self._joined.report_failure = self.report_failure
        return self._joined._services(None)

    def _require_whole(self) -> None:
        """Raise what keeps this sandbox from checking anything."""
        if self.fault is not None:
            raise self.fault

    def _failed(self, error: Exception, again: Callable[[], Any]) -> PluginBlockError:
        """What refuses the work that a service of this sandbox failed to check."""
        if self.report_failure is None:
            return GuardFailedError(self.name, str(error) or type(error).__name__)
        return self.report_failure(error, SERVICE, again)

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
        command = self._allowed(argv, cwd if workspace is None else workspace)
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
            raise PluginBlockError(spawn_failure(command, exc)) from exc
        finally:
            command.close()

    @refuses_when_it_fails
    def _allowed(self, argv: list[str], folder: str | Path | None) -> ConfinedCommand:
        """``argv`` as it may run here."""
        self._judge_command(argv, shown=" ".join(argv))
        return self._confine(argv, folder)

    def _judge_command(
        self, argv: list[str], *, shown: str = "", held: bool = True
    ) -> None:
        """Hold a command to the rules about programs and the network.

        It is ``held`` unless it runs here where no kernel rule can hold its writes.
        """
        if self._profile.syscall == "pure":
            self._violate("syscall", "spawn", "subprocess execution is denied")
        if self._profile.syscall == "fs" and self._profile.fs_write == "deny":
            self._violate("syscall", "spawn", "read-only subprocess is denied")
        if self._profile.network == "deny" and may_use_network(argv):
            shown = shown or " ".join(argv[:1])
            self._violate("network", shown, "network command denied")
        if not held and self._os_enforce == "require":
            self._violate("syscall", "spawn", NO_KERNEL_RULE)

    @refuses_when_it_fails
    def confined(
        self,
        argv: list[str],
        folder: str | Path | None,
        *,
        write_allow: Sequence[str] = (),
    ) -> list[str]:
        """See :class:`~kohakuterrarium.utils.policies.ProgramPolicy`."""
        if not self._enabled:
            return argv
        self._judge_command(argv)
        return self._confine(argv, folder, own=write_allow, started_elsewhere=True).argv

    @refuses_when_it_fails
    def limits_for(self, folder: Path | None) -> FolderLimits:
        """See :class:`~kohakuterrarium.utils.policies.ProgramPolicy`."""
        if not self._enabled or self._audit:
            return FolderLimits()
        cwd = self._live_cwd()
        denied = [_configured(one, cwd) for one in denied_paths(self._profile)]
        enforced = self._os_enforce != "off" and confinement_backend() is not None
        rules = (self._profile.fs_write, *map(str, denied), *self._write_allow, cwd)
        return limits_of_folder(
            folder,
            network=self._profile.network != "deny",
            refuses=lambda path, operation: self._path_denials(path, operation, cwd),
            denied=map(real_path, denied),
            confined=self._os_enforce == "require",
            rules="\n".join(map(str, rules)) if enforced else "",
        )

    def gaps(self) -> list[dict[str, Any]]:
        """What this sandbox does not hold back, for the pages that show it."""
        if not self._enabled:
            return []
        if self._audit:
            return [{"what": "audit", "names": [], "first": True}]
        profile = self._profile
        return gaps_of(
            self._context.host_agent if self._context is not None else None,
            commands=profile.syscall != "pure"
            and not (profile.syscall == "fs" and profile.fs_write == "deny")
            and not (self._os_enforce == "require" and confinement_backend() is None),
            writes_free=self.leaves_commands_free(),
            reads=profile.fs_read == "broad",
            hosts=not self.judges_hosts(),
        )

    def _confine(
        self,
        argv: list[str],
        folder: str | Path | None,
        own: Sequence[str] = (),
        started_elsewhere: bool = False,
    ) -> ConfinedCommand:
        """Wrap ``argv`` so the kernel enforces the write policy, when it can."""
        if self._audit or self._os_enforce == "off":
            return ConfinedCommand(argv)
        backend = confinement_backend()
        if backend is None:
            if self._os_enforce == "require":
                self._violate("syscall", "spawn", NO_KERNEL_RULE)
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
            own=tuple(own),
            closed_ports=self._closed_ports(),
            started_elsewhere=started_elsewhere,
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
        for one in without_braces(pattern.replace("\\", "/")):
            self._check_glob_pattern(one, base, cwd)

    def _check_glob_pattern(self, pattern: str, base: Path, cwd: Path) -> None:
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
            self._violate(axis, str(path), f"{tool_name}: {reason}", cwd)

    def _path_denials(
        self, path: Path, operation: str, cwd: Path
    ) -> list[tuple[str, str]]:
        """Every ``(axis, reason)`` the file policy has against ``path``."""
        axis = "fs_write" if operation == "write" else "fs_read"
        level = getattr(self._profile, axis)
        writing = axis == "fs_write"
        roots = workspace_roots(cwd) if writing else [str(cwd)]
        outside = (axis, f"path is outside working directory ({cwd})")
        # A share is not asked where a path leads that is refused whatever it says.
        if level == "workspace" and _on_other_share(
            path, [*roots, *(self._write_allow if writing else ())], cwd
        ):
            return [outside]
        resolved = real_path(path)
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
        if level == "workspace" and not self._under(resolved, roots, cwd):
            denials.append(outside)
        return denials

    def check_write(self, path: str | Path) -> str | None:
        """Why writing ``path`` is refused, or ``None`` to allow it."""
        if not self._enabled:
            return None
        try:
            return self._write_denial(path)
        except GuardFailedError as failed:
            return str(failed)

    @refuses_when_it_fails
    def _write_denial(self, path: str | Path) -> str | None:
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
            return f"host '{host}' {NOT_LISTED}"
        return None

    def check_host(self, host: str, port: int) -> str | None:
        """Why a connection to ``host:port`` is refused, or ``None`` to allow it."""
        if not self._enabled:
            return None
        try:
            return self._host_denial(host, port)
        except GuardFailedError as failed:
            return str(failed)

    @refuses_when_it_fails
    def _host_denial(self, host: str, port: int) -> str | None:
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
        if self.fault is not None and self.refuses_unchecked:
            return "deny"
        return self._profile.network if self._enabled else "allow"

    def judges_hosts(self) -> bool:
        """Whether this policy has a rule about which hosts may be reached."""
        return self._enabled and (
            self.network_mode() == "deny" or bool(self._network_allowlist)
        )

    def leaves_commands_free(self) -> bool:
        """Whether this policy is on and yet no system rule holds back a command."""
        if not self._enabled or self._audit or self._os_enforce == "require":
            return False
        return self._os_enforce == "off" or confinement_backend() is None

    def requires_os_confinement(self) -> bool:
        """Whether every spawned process must run under kernel confinement."""
        return self.refuses_unchecked and (
            self._os_enforce == "require" or self.fault is not None
        )

    def _violate(
        self, axis: str, requested: str, message: str, cwd: Path | None = None
    ) -> None:
        full = f"SandboxViolation[{axis}]: {message} ({hide_logins(requested)})"
        if self._audit:
            logger.warning(full)
            return
        raise PluginBlockError(full + self._way_out(axis, requested, message, cwd))

    def _way_out(
        self, axis: str, requested: str, message: str, cwd: Path | None
    ) -> str:
        """Where the user switches what was refused; empty for what KT itself keeps shut."""
        if self._locked():
            return (
                " The sandbox plugin refuses it and is locked: that ends when KT is "
                f"started with {UNLOCK_ENV}=1."
            )
        if message.endswith("path is denied"):
            own = [str(p) for p in self.options.get("fs_deny") or []]
            path = real_path(Path(requested))
            option = "fs_deny" if cwd and self._under(path, own, cwd) else ""
        elif said := host_switched_at(message):
            return said
        elif "unparseable" in message:
            option = "network_allowlist"
        elif message == NO_KERNEL_RULE:
            option = "os_enforce"
        else:
            option = {"tool": "blocked_tools"}.get(axis, axis)
        return switched_at(option) if option else ""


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


def _on_other_share(path: Path, roots: Sequence[str], cwd: Path) -> bool:
    """Whether ``path`` is on a network share of Windows that has none of ``roots``."""
    drive = os.path.splitdrive(os.path.abspath(path))[0].lower()
    return drive.startswith("\\\\") and all(
        os.path.splitdrive(real_path(_configured(one, cwd)))[0].lower() != drive
        for one in roots
    )


def _is_relative_to(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False
