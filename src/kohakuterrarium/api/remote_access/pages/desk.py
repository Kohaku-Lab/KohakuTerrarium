"""Pairing a page: a code that somebody types, bound to one website.

The steps are those of a device: code, number to compare, answer. Wrong codes count for
the website that sent them, so that no website can use up the code meant for another.
"""

from collections import Counter
from typing import Any

from kohakuterrarium.api.remote_access.pairing.desk import (
    PairingDesk,
    PairingRequest,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# It ends the tries of that website only, never the code.
_MAX_WRONG_CODES = 5
_MAX_WEBSITES = 1000
_MAX_NAME = 253


class PageDesk(PairingDesk):
    """The code shown for one more page, and the page that waits now."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._wrong: Counter[str] = Counter()

    def _new_value(self) -> str:
        self._wrong = Counter()
        return super()._new_value()

    def claim(
        self, value: str, agent: str, page: str = "", at: str = ""
    ) -> PairingRequest | None:
        """Use the code up for a page; a website with too many wrong ones gets no more."""
        if self._wrong[page] >= _MAX_WRONG_CODES:
            return None
        return super().claim(value, agent, page, at)

    def _note_wrong(self, page: str) -> None:
        if len(self._wrong) >= _MAX_WEBSITES:
            self._wrong.clear()
        self._wrong[page] += 1
        logger.warning("A website brought a wrong code", website=page[:_MAX_NAME])


__all__ = ["PageDesk"]
