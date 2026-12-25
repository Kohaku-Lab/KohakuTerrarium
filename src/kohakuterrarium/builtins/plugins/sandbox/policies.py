"""The rules of a sandbox for components that work outside a tool call."""

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kohakuterrarium.builtins.plugins.sandbox.plugin import SandboxPlugin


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

    def __init__(self, plugin: "SandboxPlugin") -> None:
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

    def __init__(self, plugin: "SandboxPlugin") -> None:
        self._plugin = plugin

    def check(self, path: str | Path) -> str | None:
        return self._plugin.check_write(path)
