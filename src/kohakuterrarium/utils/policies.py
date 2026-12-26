"""Interfaces of the policy services a sandbox publishes to tool contexts.

``ToolContext.runtime_services["network_policy"]`` and ``["write_policy"]``
satisfy these; consumers depend on them rather than on a sandbox class.
``switched_at`` says where the user changes what a sandbox refuses.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

# Why a sandbox refuses a host.
NETWORK_DENIED = "network access denied"
HOST_API_DENIED = "is a KohakuTerrarium API server on this machine"
NOT_LISTED = "not allowlisted"

# What the page calls the options of the sandbox plugin that refuse something.
SWITCHES = {
    "network": "Network access",
    "network_allowlist": "Allowed hosts",
    "host_api": "Reach KT itself",
    "fs_read": "File reading",
    "fs_write": "File writing",
    "fs_deny": "Blocked paths",
    "syscall": "Running commands",
    "os_enforce": "OS write isolation",
    "blocked_tools": "Blocked tools",
}
_NETWORK = {
    NETWORK_DENIED: "network",
    NOT_LISTED: "network_allowlist",
    HOST_API_DENIED: "host_api",
}


@dataclass(frozen=True)
class FolderLimits:
    """What a sandbox leaves to programs on a computer of their own, and to those a
    long-lived program starts here.

    ``reads`` and ``writes`` are about the one folder they are given, ``hidden`` the
    paths in it, relative with ``/``, that they may not see. ``confined`` demands a
    kernel rule for every program on this computer; ``rules`` changes with what such a
    program is held to.
    """

    network: bool = True
    reads: bool = True
    writes: bool = True
    hidden: tuple[str, ...] = ()
    confined: bool = False
    rules: str = ""


@runtime_checkable
class ProgramPolicy(Protocol):
    """Hold programs that somebody else starts and keeps running.

    The ``subprocess_runner`` of a sandbox is one too.
    """

    def confined(
        self,
        argv: list[str],
        folder: Path | None,
        *,
        write_allow: Sequence[str] = (),
    ) -> list[str]:
        """``argv`` to start instead, once, so that the kernel holds its writes where it
        can; raises ``PluginBlockError`` when the program may not run at all.

        ``folder`` is the workspace; ``write_allow`` names the folders of the program
        itself, which it may write in any case.
        """

    def limits_for(self, folder: Path | None) -> FolderLimits:
        """What programs may do that see ``folder`` from a computer of their own."""


@runtime_checkable
class NetworkPolicy(Protocol):
    """Decide connections made outside the tool hooks, such as by a proxy."""

    @property
    def mode(self) -> str:
        """The network level in force: ``"allow"`` or ``"deny"``."""

    @property
    def requires_os_confinement(self) -> bool:
        """Whether every spawned process must run under kernel confinement."""

    def check(self, host: str, port: int) -> str | None:
        """``None`` to allow a connection to ``host:port``, or why it is refused."""


@runtime_checkable
class WritePolicy(Protocol):
    """Decide file writes made outside a tool call, such as a saved download."""

    def check(self, path: str | Path) -> str | None:
        """``None`` to allow writing ``path``, or why it is refused."""


def switched_at(option: str) -> str:
    """The sentence that follows a refusal by ``option`` of the sandbox plugin."""
    return (
        " The sandbox plugin refuses it. The user can change that for this session: its "
        f'tab Settings, Tools & Plugins, Plugins, sandbox, "{SWITCHES[option]}" '
        f"(option {option})."
    )


def host_switched_at(reason: str) -> str:
    """The same for the ``reason`` why a host is refused; empty for one of others."""
    found = (option for said, option in _NETWORK.items() if said in reason)
    option = next(found, "")
    return switched_at(option) if option else ""
