"""A newer release, said once at start: for an install the launcher manages (the one-line
installers, the desktop app) or a package manager, unless the update mode is ``manual``. The
feed is read through the launcher's cache (``check_cache_hours``), off the UI thread, and
nothing is installed: the notice names the command that does it."""

import asyncio
from typing import Any

from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.launcher import settings as launcher_settings
from kohakuterrarium.launcher.feeds import FeedError, resolve_feed
from kohakuterrarium.launcher.migration import is_launcher_install
from kohakuterrarium.launcher.package_install import (
    HOW_TO_ADD_SOURCE,
    package_install,
)
from kohakuterrarium.launcher.tree_ops import TreeOpError, read_active_pointer
from kohakuterrarium.launcher.update_runner import newer_than_package
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def newer_release() -> str | None:
    """The newest release's version when it is not the one running, else None."""
    package = package_install()
    if package is None and not is_launcher_install():
        return None
    cfg = launcher_settings.load()
    if cfg.update.mode == "manual":
        return None
    try:
        if package is not None:
            return newer_than_package(package)
        target = resolve_feed(cfg)
    except (FeedError, TreeOpError, OSError) as exc:
        logger.debug("update check failed", error=str(exc))
        return None
    active = read_active_pointer()
    if active is None or target.version == active.version:
        return None
    return target.version


def update_command() -> str:
    """The command that updates this install, or the page that says how."""
    package = package_install()
    if package is None:
        return "kt self-update"
    return package.update_command() if package.has_source else HOW_TO_ADD_SOURCE


async def notice(app: Any) -> None:
    """Tells ``app``'s user about a newer release, if there is one."""
    version = await asyncio.to_thread(newer_release)
    if version:
        app.notify(
            say(
                "KohakuTerrarium {version} is out · {command}",
                version=version,
                command=update_command(),
            ),
            "info",
        )


__all__ = ["newer_release", "notice"]
