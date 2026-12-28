"""What is newer than the KT that runs: a release, or the release's own desktop app.

Nothing is installed here; the feed is read through its cache. Blocking.
"""

import os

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


def update_command() -> str:
    """The command that updates this install, or tells how."""
    package = package_install()
    if package is None or not package.has_source:
        return "kt self-update"
    return package.update_command() or update_there(package)


def older_shell() -> dict[str, str] | None:
    """The versions of the desktop app this KT runs in and of the ``release`` it runs, when
    the app is the older one. An app carries the release it was built with. A package
    manager updates both as one."""
    if os.environ.get(SHELL_ENV) != TAURI or package_install() is not None:
        return None
    shell, release = bundled_version(), running_release()
    if not shell or not release or not is_newer(release, shell):
        return None
    return {"version": shell, "release": release}


__all__ = ["newer_release", "older_shell", "update_command"]
