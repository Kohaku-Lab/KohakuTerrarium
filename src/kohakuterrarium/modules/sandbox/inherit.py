"""Sandbox options a spawned creature runs with: its parent's, narrowed.

A child starts from its parent's options. What the child's own config sets
can tighten an axis and never loosen one.
"""

import os
from typing import Any, Callable

from kohakuterrarium.modules.sandbox.profile import SYSCALL_LEVELS, SandboxProfile

# Each axis from tightest to loosest.
LEVELS: dict[str, tuple[str, ...]] = {
    "fs_read": ("deny", "workspace", "broad"),
    "fs_write": ("deny", "workspace", "broad"),
    "network": ("deny", "allow"),
    "syscall": SYSCALL_LEVELS,
    "backend": ("auto", "audit", "off"),
    "os_enforce": ("require", "auto", "off"),
    "host_api": ("deny", "allow"),
}
PROFILE_AXES = ("fs_read", "fs_write", "network", "syscall")
MERGED_LISTS = ("fs_deny", "blocked_tools")


def _tighter(axis: str, first: Any, second: Any) -> Any:
    """The tighter of two values of ``axis``; ``first`` when either is unknown."""
    order = LEVELS[axis]
    if first not in order or second not in order:
        return first
    return order[min(order.index(first), order.index(second))]


def _anchored(path: Any, base: str) -> str:
    """``path`` unchanged when absolute or home-relative, else under ``base``."""
    text = str(path)
    if text.startswith("~") or os.path.isabs(text):
        return text
    return os.path.normpath(os.path.join(base, text))


def _merged(first: Any, second: Any) -> list[str]:
    return list(dict.fromkeys([*(first or []), *(second or [])]))


def child_options(
    parent: dict[str, Any],
    configured: dict[str, Any],
    *,
    parent_profile: SandboxProfile,
    child_profile: SandboxProfile,
    parent_may_write: Callable[[str], bool],
    parent_dir: str,
    child_dir: str,
) -> dict[str, Any]:
    """``parent``'s options with ``configured`` applied where it is tighter.

    ``configured`` is what the child's own config sets, ``child_profile`` the
    profile those settings resolve to. A relative ``fs_write_allow`` entry is
    made absolute against the directory of the creature that wrote it, so it
    names the same place for both; ``parent_may_write`` then judges each path
    the child asks for. Variables in the parent's entries are expanded first;
    a child entry holding one is dropped, never expanded.
    """
    options = dict(parent)
    options["enabled"] = True
    profile_set = "profile" in configured
    for axis in PROFILE_AXES:
        if profile_set or configured.get(axis) not in (None, "default"):
            options[axis] = _tighter(
                axis, getattr(parent_profile, axis), getattr(child_profile, axis)
            )
    for axis in ("backend", "os_enforce", "host_api"):
        if axis in configured and axis in parent:
            options[axis] = _tighter(axis, parent[axis], configured[axis])
    for key in MERGED_LISTS:
        options[key] = _merged(parent.get(key), configured.get(key))
    asked = [
        _anchored(p, child_dir)
        for p in configured.get("fs_write_allow") or []
        if "$" not in str(p)
    ]
    options["fs_write_allow"] = _merged(
        [
            _anchored(os.path.expandvars(str(p)), parent_dir)
            for p in parent.get("fs_write_allow") or []
        ],
        [path for path in asked if parent_may_write(path)],
    )
    options["locked"] = bool(parent.get("locked") or configured.get("locked"))
    _narrow_allowlist(options, parent, configured)
    return options


def _narrow_allowlist(
    options: dict[str, Any], parent: dict[str, Any], configured: dict[str, Any]
) -> None:
    """Keep only hosts both lists allow; no common host closes the network."""
    ours = [str(h).lower() for h in parent.get("network_allowlist") or []]
    theirs = [str(h).lower() for h in configured.get("network_allowlist") or []]
    if not ours or not theirs:
        options["network_allowlist"] = ours or theirs
        return
    common = [host for host in ours if host in theirs]
    options["network_allowlist"] = common
    if not common:
        options["network"] = "deny"


def is_wider(
    now: dict[str, Any],
    then: dict[str, Any],
    *,
    now_profile: SandboxProfile,
    then_profile: SandboxProfile,
) -> bool:
    """Whether a sandbox with the options ``then`` holds back less than with ``now``."""

    def looser(axis: str, first: Any, second: Any) -> bool:
        return _tighter(axis, first, second) != second

    def names(options: dict[str, Any], key: str) -> set[str]:
        return {str(one) for one in options.get(key) or ()}

    hosts = {str(one).lower() for one in now.get("network_allowlist") or ()}
    others = {str(one).lower() for one in then.get("network_allowlist") or ()}
    return (
        bool(now.get("enabled", True)) > bool(then.get("enabled", True))
        or bool(now.get("locked")) > bool(then.get("locked"))
        or any(
            looser(axis, getattr(now_profile, axis), getattr(then_profile, axis))
            for axis in PROFILE_AXES
        )
        or any(
            looser(axis, now.get(axis), then.get(axis))
            for axis in ("backend", "os_enforce", "host_api")
        )
        or any(names(now, key) - names(then, key) for key in MERGED_LISTS)
        or bool(names(then, "fs_write_allow") - names(now, "fs_write_allow"))
        or bool(hosts and (not others or others - hosts))
    )
