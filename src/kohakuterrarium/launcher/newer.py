"""What is newer than the KT that runs: a release, or the release's own desktop app.

Nothing is installed here; the feed is asked once in ``update.check_cache_hours`` at most,
for the page and the terminal together. Blocking.
"""

import os
from pathlib import Path

from kohakuterrarium.launcher import settings as _settings
from kohakuterrarium.launcher.feeds import FeedError, newest_version
from kohakuterrarium.launcher.keeping import running_release
from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import package_install
from kohakuterrarium.launcher.pointer import left_version, read_active_pointer
from kohakuterrarium.launcher.tree_ops import TreeOpError
from kohakuterrarium.launcher.trouble.managed import update_there
from kohakuterrarium.launcher.update_runner import bundled_version, newer_than_package
from kohakuterrarium.launcher.versions import is_newer

# What the Tauri app says of itself to the server it starts (``backend.rs``).
SHELL_ENV, TAURI = "KT_DESKTOP_SHELL", "tauri"
# Written by the build (``scripts/shell_version.py``); a checkout has none.
SHELL_VERSION = Path(__file__).resolve().parents[1] / "shell_version.txt"
# The first desktop app that leaves out a version its user went back from.
HEEDS_LEFT = "3.0.0rc1"


def newer_release() -> str | None:
    """The newest release's version when it is newer than the one running, or pinned; not
    the one the user went back from, and none where they want to hear of none."""
    package = package_install()
    if package is None and not is_launcher_install():
        return None
    cfg = _settings.load()
    if cfg.update.mode == "manual":
        return None
    try:
        if package is not None:
            return newer_than_package(package)
        newest = newest_version(cfg)
    except (FeedError, TreeOpError, OSError) as exc:
        get_logger().debug("newer: the feed did not answer: %s", exc)
        return None
    active = read_active_pointer()
    if active is None or newest == active.version:
        return None
    if cfg.pinned_version:
        return newest
    unwanted = newest == left_version() or not is_newer(newest, active.version)
    return None if unwanted else newest


def version_that_returns() -> str | None:
    """The version the user went back from, when the desktop app they have is so old that
    its "Install on launch" brings that one again; whether that is chosen is not looked at.
    """
    if os.environ.get(SHELL_ENV) != TAURI or package_install() is not None:
        return None
    shell = bundled_version()
    if not shell or not is_newer(HEEDS_LEFT, shell) or _settings.load().pinned_version:
        return None
    return left_version()


def update_command() -> str:
    """The command that updates this install, or tells how."""
    package = package_install()
    if package is None or not package.has_source:
        return "kt self-update"
    return package.update_command() or update_there(package)


def older_shell() -> dict[str, str] | None:
    """The versions of the desktop app this KT runs in, of the ``release`` it runs, and that
    in which the app itself ``changed`` last, when that was since. An app carries the release it was built with. A
    package manager updates both as one."""
    if os.environ.get(SHELL_ENV) != TAURI or package_install() is not None:
        return None
    shell, release = bundled_version(), running_release()
    changed = _shell_changed_in()
    if not shell or not release or not is_newer(changed, shell):
        return None
    return {"version": shell, "release": release, "changed": changed}


def _shell_changed_in() -> str:
    """The version in which the desktop app changed last; empty when no build says it."""
    try:
        return SHELL_VERSION.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


__all__ = ["newer_release", "older_shell", "update_command", "version_that_returns"]
