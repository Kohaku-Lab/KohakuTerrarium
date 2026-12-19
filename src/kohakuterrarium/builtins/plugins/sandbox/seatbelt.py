"""Kernel write enforcement for sandboxed subprocesses on macOS.

Builds a Seatbelt (``sandbox-exec``) profile from a :class:`SandboxProfile`'s
write axis so a spawned command and every process it starts can only write
where the plugin policy allows, whatever the command itself does.
"""

import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path

from kohakuterrarium.builtins.plugins.sandbox.roots import (
    denied_paths,
    expand,
    write_roots,
)
from kohakuterrarium.modules.sandbox.profile import SandboxProfile
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

SANDBOX_EXEC = "/usr/bin/sandbox-exec"

# Programs and services that start work outside the caller's sandbox
# (LaunchServices, Apple Events, launchd jobs).
_LAUNCHERS: tuple[str, ...] = ("/usr/bin/open", "/usr/bin/osascript", "/bin/launchctl")
# Control sockets of daemons and multiplexers that run commands unconfined.
_CONTROL_SOCKETS: tuple[str, ...] = (
    "/var/run/docker.sock",
    "~/.docker/run",
    "~/Library/Containers/com.docker.docker/Data",
    "~/.colima",
    "~/.orbstack/run",
    "~/.local/share/containers/podman",
    "~/.screen",
    "~/Library/Application Support/iTerm2",
)

_LAUNCH_SERVICES: tuple[str, ...] = (
    '(global-name "com.apple.coreservices.launchservicesd")',
    '(global-name-prefix "com.apple.lsd.")',
    '(global-name "com.apple.coreservices.appleevents")',
)


@functools.cache
def _profile_applies() -> bool:
    """Whether ``sandbox-exec`` can apply a profile from this process.

    The kernel refuses a second profile to a process that already runs under
    one, so this is false for a process started inside a Seatbelt sandbox.
    """
    try:
        probe = subprocess.run(
            [SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"],
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if probe.returncode != 0:
        logger.warning(
            "Seatbelt profile cannot be applied here; subprocesses run with "
            "whatever confinement this process already has"
        )
    return probe.returncode == 0


def seatbelt_available() -> bool:
    """Whether this process can confine subprocesses with ``sandbox-exec``."""
    return (
        sys.platform == "darwin"
        and shutil.which(SANDBOX_EXEC) is not None
        and _profile_applies()
    )


def _real_paths(path: str, cwd: Path) -> list[str]:
    """The literal and symlink-resolved absolute forms of ``path``."""
    expanded = expand(path, cwd)
    forms = {os.path.normpath(str(expanded)), os.path.realpath(expanded)}
    return sorted(forms)


def _quote(path: str) -> str:
    escaped = path.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _subpaths(paths: list[str], cwd: Path) -> list[str]:
    seen: list[str] = []
    for path in paths:
        for form in _real_paths(path, cwd):
            if form not in seen:
                seen.append(form)
    return [f"(subpath {_quote(p)})" for p in seen]


def _tmux_socket_dirs() -> list[str]:
    """Where tmux may keep this user's server sockets (none without POSIX uids)."""
    getuid = getattr(os, "getuid", None)
    if getuid is None:
        return []
    bases = {
        "/tmp",
        os.environ.get("TMUX_TMPDIR") or "",
        os.environ.get("TMPDIR") or "",
    }
    return [f"{base.rstrip('/')}/tmux-{getuid()}" for base in sorted(bases) if base]


def _ancestors(paths: list[str], cwd: Path) -> list[str]:
    """Every parent directory of ``paths`` below the filesystem root."""
    seen: list[str] = []
    for path in paths:
        for form in _real_paths(path, cwd):
            for parent in Path(form).parents:
                text = str(parent)
                if text != parent.anchor and text not in seen:
                    seen.append(text)
    return [f"(literal {_quote(p)})" for p in seen]


def build_write_profile(
    profile: SandboxProfile,
    workspace: Path,
    *,
    write_allow: tuple[str, ...] | list[str] = (),
    closed_ports: tuple[int, ...] | list[int] = (),
) -> str:
    """Seatbelt profile text enforcing ``profile``'s write axis.

    ``fs_write=workspace`` allows the working directory, temporary roots and
    user caches; ``fs_deny`` paths, and the directory entries above them, are
    carved out of that, and ``write_allow`` entries are carved back in, so an
    exception such as ``~/.ssh/sockets`` survives a denied ``~/.ssh``.
    ``fs_write=deny`` allows only devices. Seatbelt applies the last matching
    rule. Launchers that would run work outside the sandbox are refused, and
    so is every TCP connection to one of ``closed_ports``; reads and the rest
    of the network are left open.
    """
    lines = ["(version 1)", "(allow default)"]
    if profile.fs_write != "broad":
        lines.append("(deny file-write*)")
        allowed = write_roots(profile, workspace)
        lines.append(f"(allow file-write* {' '.join(_subpaths(allowed, workspace))})")
    denied = denied_paths(profile)
    if denied:
        rules = _subpaths(denied, workspace) + _ancestors(denied, workspace)
        lines.append(f"(deny file-write* {' '.join(rules)})")
    if write_allow and profile.fs_write != "deny":
        lines.append(
            f"(allow file-write* {' '.join(_subpaths(list(write_allow), workspace))})"
        )
    launchers = " ".join(f"(literal {_quote(p)})" for p in _LAUNCHERS)
    lines.append(f"(deny process-exec {launchers})")
    lines.append(f"(deny mach-lookup {' '.join(_LAUNCH_SERVICES)})")
    sockets = [*_CONTROL_SOCKETS, *_tmux_socket_dirs()]
    lines.append(f"(deny network-outbound {' '.join(_subpaths(sockets, workspace))})")
    if closed_ports:
        remotes = " ".join(f'(remote tcp "*:{int(port)}")' for port in closed_ports)
        lines.append(f"(deny network-outbound {remotes})")
    return "\n".join(lines) + "\n"


def confine_argv(argv: list[str], seatbelt_profile: str) -> list[str]:
    """``argv`` re-rooted under ``sandbox-exec`` with ``seatbelt_profile``."""
    return [SANDBOX_EXEC, "-p", seatbelt_profile, *argv]
