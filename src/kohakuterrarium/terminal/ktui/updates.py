"""A newer release, said once at start: for an install the launcher manages (the one-line
installers, the desktop app) or a package manager, unless the update mode is ``manual``. The
feed is read through the launcher's cache (``check_cache_hours``), off the UI thread, and
nothing is installed: the notice names the command that does it. The same for packages, once
a day."""

import asyncio
from typing import Any

from kohakuterrarium.hosting.installs.replaced import Replaced, running_install
from kohakuterrarium.launcher.newer import newer_release, update_command
from kohakuterrarium.packages.installed.newer import UPDATE_ALL, keep_looking, to_tell
from kohakuterrarium.packages.installed.newer_words import NEWER_ONES
from kohakuterrarium.terminal.ktui.words import say

LOOK_SECONDS = 15.0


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


def replaced_line(found: Replaced) -> str:
    """What to tell the user of a KT that runs while ``found`` is installed."""
    if not found.version:
        return say("KT was removed from this computer · the one open here can fail")
    if found.harmed:
        return say(
            "An update replaced files of the KT open here · close it and start it again"
        )
    return say(
        "KohakuTerrarium {version} is installed · close this one and start it again to "
        "use it",
        version=found.version,
    )


async def watch_own(app: Any) -> None:
    """Tells ``app``'s user, once each time, when another KT was installed in the place
    of the one that runs."""
    told = None
    while True:
        found = await asyncio.to_thread(running_install.look)
        if found is not None and found != told:
            app.notify(replaced_line(found), "warning" if found.harmed else "info")
        told = found
        await asyncio.sleep(LOOK_SECONDS)


async def watch_packages(app: Any) -> None:
    """Looks for newer versions of the installed packages, and tells ``app``'s user."""

    async def tell() -> None:
        if names := await asyncio.to_thread(to_tell):
            app.notify(say(NEWER_ONES, names=names, command=UPDATE_ALL), "info", ttl=10)

    await tell()
    await keep_looking(tell)


__all__ = ["notice", "watch_own", "watch_packages"]
