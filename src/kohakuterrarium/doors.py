"""Where every console command begins, and ``kt`` for the launcher (``-m`` this module).

Nothing but the standard library is needed to get here, so an install that is not whole
is told in sentences.
"""

import functools
import os
import sys
import threading
import traceback
from collections.abc import Callable, Sequence

from kohakuterrarium.errors import NoHomeError
from kohakuterrarium.launcher.paths import package_releases_dir
from kohakuterrarium.launcher.terminal import OLD_COMMAND_ENV
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.install.checkout import asks_anew
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    disable_stderr_logging,
    get_logger,
)

explained = deferred("kohakuterrarium.utils.install.trouble:explained")
outdated_lines = deferred("kohakuterrarium.utils.install.trouble:outdated_lines")
translated = deferred("kohakuterrarium.core.config.words:translated")
note_start = deferred("kohakuterrarium.launcher.keeping:note_start")
tidy = deferred("kohakuterrarium.launcher.keeping:tidy")
triage_alone = deferred("kohakuterrarium.hosting.triage.alone:main")
leave_older_copies = deferred(
    "kohakuterrarium.hosting.installs.follow:leave_older_copies"
)
renew_commands = deferred("kohakuterrarium.hosting.installs.follow:renew_commands")

logger = get_logger(__name__)


def _tell(lines: Sequence[str]) -> None:
    configure_utf8_stdio(log=False)
    print("\n".join(lines), file=sys.stderr)


def _is_triage() -> bool:
    """Whether this is ``kt triage`` before it began its work."""
    begun = "kohakuterrarium.hosting.triage.triage" in sys.modules
    return sys.argv[1:2] == ["triage"] and not begun


def told_of_install(command: Callable[..., int]) -> Callable[..., int]:
    """``command``, saying in sentences when it cannot run for an install not whole, or
    for a user without a home folder. ``kt triage`` runs then without the rest of KT."""

    @functools.wraps(command, updated=())
    def run(*args, **kwargs) -> int:
        try:
            if asks_anew() and (lines := outdated_lines()):
                _tell(lines)
            return command(*args, **kwargs)
        except NoHomeError as error:
            print(translated(str(error)), file=sys.stderr)
            return 1
        except Exception as error:
            lines = explained(error)
            if not lines and _is_triage():
                lines = traceback.format_exc().splitlines()
            if not lines:
                raise
            disable_stderr_logging()
            logger.info("the install is not whole", error=str(error), exc_info=True)
            _tell(lines)
            return triage_alone(sys.argv[2:], lines) if _is_triage() else 1

    return run


kt = told_of_install(deferred("kohakuterrarium.cli:main"))
ui = told_of_install(deferred("kohakuterrarium.cli.entry.ui:main"))
cli = told_of_install(deferred("kohakuterrarium.cli.entry.cli:main"))
tui = told_of_install(deferred("kohakuterrarium.cli.entry.tui:main"))
legacy_cli = told_of_install(deferred("kohakuterrarium.cli.entry.cli:legacy_main"))
legacy_tui = told_of_install(deferred("kohakuterrarium.cli.entry.tui:legacy_main"))
aio = told_of_install(deferred("kohakuterrarium.cli.worker.aio:run"))


def main() -> int:
    """``kt`` of a release that the launcher unpacked, which looks after the older ones."""
    if os.environ.pop(OLD_COMMAND_ENV, ""):
        _renew()
    threading.Thread(target=_tidy, name="kt-old-releases", daemon=True).start()
    code = kt()
    if not code:
        note_start()
    return code


def _renew() -> None:
    """Put this version's ``kt`` in the place of the older one that was typed; an install
    that is not whole leaves it, and ``kt`` says what is wrong."""
    try:
        renew_commands()
    except Exception as error:
        logger.info("the older commands stay", error=str(error), exc_info=True)


def _tidy() -> None:
    tidy()
    if package_releases_dir().is_dir():
        leave_older_copies()


if __name__ == "__main__":
    sys.exit(main())
