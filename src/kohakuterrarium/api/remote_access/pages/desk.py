"""Pairing a page: a short code that somebody types, bound to one website.

The steps are those of a device: code, number to compare, answer. Wrong codes count for
the website that sent them, so that no website can use up the code meant for another.
"""

import secrets
from collections import Counter
from typing import Any

from kohakuterrarium.api.remote_access.pairing.desk import (
    MAX_WRONG_CODES,
    PairingDesk,
    PairingRequest,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Without signs that are easily taken for one another.
_SIGNS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_CODE_CHARS = 8
_MAX_WEBSITES = 1000
_MAX_NAME = 253


def shown(code: str) -> str:
    """A code as people read it: two groups of four."""
    return f"{code[:4]}-{code[4:]}"


class PageDesk(PairingDesk):
    """The code shown for one more page, and the page that waits now."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self._wrong: Counter[str] = Counter()

    def _new_value(self) -> str:
        self._wrong = Counter()
        return "".join(secrets.choice(_SIGNS) for _ in range(_CODE_CHARS))

    def claim(self, value: str, agent: str, page: str = "") -> PairingRequest | None:
        """Use the code up for a page; a website with too many wrong ones gets no more."""
        if self._wrong[page] >= MAX_WRONG_CODES:
            return None
        typed = "".join(sign for sign in value.upper() if sign.isalnum())
        return super().claim(typed, agent, page)

    def _note_wrong(self, page: str) -> None:
        if len(self._wrong) >= _MAX_WEBSITES:
            self._wrong.clear()
        self._wrong[page] += 1
        logger.warning("A website brought a wrong code", website=page[:_MAX_NAME])


__all__ = ["PageDesk", "shown"]
