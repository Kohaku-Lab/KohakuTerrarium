"""What stands around every command, and loads nothing until one fails."""

import functools
import sys
from collections.abc import Callable

from kohakuterrarium.errors import NoHomeError
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import (
    configure_utf8_stdio,
    disable_stderr_logging,
    get_logger,
)

explained = deferred("kohakuterrarium.utils.install.trouble:explained")

translated = deferred("kohakuterrarium.core.config.words:translated")

logger = get_logger(__name__)


def told_of_install(command: Callable[..., int]) -> Callable[..., int]:
    """``command``, saying in sentences when it cannot run for an install not whole, or
    for a user without a home folder."""

    @functools.wraps(command, updated=())
    def run(*args, **kwargs) -> int:
        try:
            return command(*args, **kwargs)
        except NoHomeError as error:
            print(translated(str(error)), file=sys.stderr)
            return 1
        except Exception as error:
            if not (lines := explained(error)):
                raise
            disable_stderr_logging()
            logger.info("the install is not whole", error=str(error), exc_info=True)
            configure_utf8_stdio(log=False)
            print("\n".join(lines), file=sys.stderr)
            return 1

    return run


__all__ = ["told_of_install"]
