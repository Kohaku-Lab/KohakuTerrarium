"""What is being installed, told to KT's app: its notification shows it, and the phone does
not fall asleep meanwhile (``Installs.java``)."""

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.platform.phone_app import app_class

logger = get_logger(__name__)

TAKER = "Installs"


class Told:
    """The news of one program, ``name``; the same is told once."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._last: int | None = None

    def goes_on(self, done: int, total: int) -> None:
        """It is worked on; ``done`` of ``total`` bytes have arrived, 0 while unknown."""
        self._say(min(100, 100 * done // total) if total else 0)

    def rests(self) -> None:
        """Nothing is done on it now."""
        self._say(None)

    def _say(self, percent: int | None) -> None:
        if percent == self._last:
            return
        self._last = percent
        try:
            if taker := app_class(TAKER):
                taker.now(self._name, -1 if percent is None else percent)
        except Exception as error:
            logger.warning("the app did not hear of an installation", error=str(error))


__all__ = ["Told"]
