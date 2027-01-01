"""What remembers how KT is started goes over to the KT that took its place.

The Python of the terminal install, the release that runs and the copy that a package runs
from are folders of their own for each version, and the older ones are deleted. What starts
at login and the hooks of outside agents name them.
"""

from pathlib import Path

from kohakuterrarium.hosting.at_login.moved import refresh_starts
from kohakuterrarium.hosting.installs.shims import (
    SHIM_SUBCOMMANDS,
    build_plan,
    is_ours,
    refresh_installed_shims,
    shim_path,
)
from kohakuterrarium.launcher.keeping import (
    is_newest_copy,
    running_release,
    tidy_copies,
    tidy_runtimes,
)
from kohakuterrarium.launcher.paths import versions_dir
from kohakuterrarium.launcher.runtimes import (
    current_runtime,
    is_replaced,
    older_copies,
    runtime_of,
)
from kohakuterrarium.link.client.waking import renew_hooks
from kohakuterrarium.utils.install.kind import started_by
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def follow_this_kt() -> None:
    """Have both start the KT that runs the way it starts now, where they name it, one
    that is gone or one that it replaced. Those of another KT that is still there stay.
    """
    try:
        for title in refresh_starts():
            logger.info("The start at login follows KT", start=title)
        renew_hooks(_is_past)
    except OSError as exc:
        logger.warning("What starts KT could not be renewed", error=str(exc))


def renew_commands() -> None:
    """Write the ``kt`` commands of an older version, and what else starts KT, anew."""
    try:
        for line in refresh_installed_shims():
            logger.info("A command of an older version", now=line)
    except OSError as exc:
        logger.warning("The commands could not be renewed", error=str(exc))
    follow_this_kt()


def leave_older_runtimes() -> bool:
    """Delete the runtimes of the terminal install that nothing needs any more; False,
    and nothing is deleted, while a command starts another than the current one, as
    after an installer that was ended halfway."""
    current, plan = current_runtime(), build_plan()
    if current is None:
        return True
    for name in SHIM_SUBCOMMANDS:
        command = shim_path(plan, name)
        python = started_by(command)[0] if is_ours(command) else None
        if python and runtime_of(python) not in (None, current.resolve()):
            return False
    tidy_runtimes()
    return True


def leave_older_copies() -> None:
    """Delete the older versions of a package that nothing needs any more."""
    if older_copies() and is_newest_copy():
        follow_this_kt()
        tidy_copies()


def _is_past(program: str) -> bool:
    path = Path(program)
    if not path.exists() or is_replaced(path):
        return True
    if any(path.resolve().is_relative_to(one.resolve()) for one in older_copies()):
        return True
    running, releases = running_release(), versions_dir().resolve()
    if running is None or not path.resolve().is_relative_to(releases):
        return False
    return path.resolve().relative_to(releases).parts[0] != running


__all__ = [
    "follow_this_kt",
    "leave_older_copies",
    "leave_older_runtimes",
    "renew_commands",
]
