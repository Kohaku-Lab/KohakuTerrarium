"""What the services of a sandbox do when they fail themselves."""

import functools
from collections.abc import Callable
from typing import Any

from kohakuterrarium.modules.plugin.base import PluginBlockError

# Stands for the work of the services where a tool would be named.
SERVICE = "services"


def refuses_when_it_fails(check: Callable[..., Any]) -> Callable[..., Any]:
    """Refuse the work that ``check`` was asked about when it cannot tell.

    A sandbox that only logs, or is off, lets the error pass.
    """

    @functools.wraps(check)
    def checked(self: Any, *args: Any, **kwargs: Any) -> Any:
        once = functools.partial(check, self, *args, **kwargs)

        def again() -> Any:
            self._require_whole()
            return once()

        if not self.refuses_unchecked:
            return once()
        try:
            return again()
        except PluginBlockError:
            raise
        except Exception as exc:
            raise self._failed(exc, again) from exc

    return checked


__all__ = ["SERVICE", "refuses_when_it_fails"]
