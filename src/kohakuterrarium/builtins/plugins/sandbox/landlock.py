"""Kernel write enforcement for sandboxed subprocesses on Linux.

Turns a :class:`SandboxProfile`'s write axis into the list of paths a
Landlock ruleset grants, and wraps a command with the ``landlock_exec``
launcher that applies it. Landlock only grants, so an ``fs_deny`` path inside
a writable root is carved out by granting the root's other entries instead.
The launcher reads the grants from an inherited file descriptor.
"""

import functools
import json
import os
import sys
import tempfile
from pathlib import Path

from kohakuterrarium.builtins.plugins.sandbox.landlock_exec import (
    GRANTS_FD_FLAG,
    landlock_abi,
)
from kohakuterrarium.builtins.plugins.sandbox.roots import (
    denied_paths,
    expand,
    write_roots,
)
from kohakuterrarium.modules.sandbox.profile import SandboxProfile

LAUNCHER = Path(__file__).with_name("landlock_exec.py")


@functools.cache
def landlock_available() -> bool:
    """Whether this host can confine subprocesses with Landlock."""
    return landlock_abi() >= 1


def _real(path: str, cwd: Path) -> Path:
    return Path(os.path.realpath(expand(path, cwd)))


def _grant_beneath(
    path: str, denied: set[str], above_denied: set[str], out: list[str]
) -> None:
    """Grant ``path`` whole, or its entries one by one around denied paths.

    No directory above ``path`` is denied; ``above_denied`` holds every
    directory that has a denied path somewhere beneath it.
    """
    if path in denied:
        return
    if path not in above_denied:
        out.append(path)
        return
    try:
        entries = list(os.scandir(path))
    except OSError:
        return
    for entry in entries:
        if not entry.is_symlink():
            _grant_beneath(entry.path, denied, above_denied, out)


def write_grants(
    profile: SandboxProfile,
    workspace: Path,
    *,
    write_allow: tuple[str, ...] | list[str] = (),
) -> list[str]:
    """Existing paths a command may write under ``profile``'s write axis.

    Writable roots come from :func:`write_roots`; an ``fs_deny`` path
    inside one is left out along with the directories above it, so nothing
    can be created directly in those directories while their other entries
    stay writable. ``write_allow`` entries are granted even inside
    ``fs_deny``. Paths that do not exist yet cannot be granted.
    """
    denied_real = [_real(p, workspace) for p in denied_paths(profile)]
    denied = {str(p) for p in denied_real}
    above_denied = {str(parent) for p in denied_real for parent in p.parents}
    grants: list[str] = []
    for root in write_roots(profile, workspace):
        real = _real(root, workspace)
        if real.exists() and denied.isdisjoint(map(str, real.parents)):
            _grant_beneath(str(real), denied, above_denied, grants)
    if profile.fs_write != "deny":
        grants += [str(_real(p, workspace)) for p in write_allow]
    return list(dict.fromkeys(grants))


def grants_fd(grants: list[str]) -> int:
    """A non-inheritable descriptor holding ``grants`` as JSON, for the launcher.

    The caller passes it to the child with ``pass_fds`` and closes its own copy.
    """
    if hasattr(os, "memfd_create"):
        fd = os.memfd_create("kt-landlock-grants", os.MFD_CLOEXEC)
    else:
        with tempfile.TemporaryFile() as stream:
            fd = os.dup(stream.fileno())
    try:
        data = memoryview(json.dumps(grants).encode("utf-8"))
        while data:
            data = data[os.write(fd, data) :]
        os.lseek(fd, 0, os.SEEK_SET)
    except BaseException:
        os.close(fd)
        raise
    return fd


def confine_argv(argv: list[str], grants: int) -> list[str]:
    """``argv`` run through the Landlock launcher, reading grants from fd ``grants``."""
    return [
        sys.executable,
        "-I",
        "-S",
        str(LAUNCHER),
        GRANTS_FD_FLAG,
        str(grants),
        "--",
        *argv,
    ]
