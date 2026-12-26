"""A device that needs no push service: the app this KT runs in shows its notifications."""

import importlib
from functools import cache
from typing import Any

from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

# How such a device is addressed.
SCHEME = "app:"
# The class of the app that takes a message, as a push service would bring it.
TAKER = "org.kohaku.terrarium.Notices"


@cache
def _taker() -> Any:
    """That class; None where KT runs in no app."""
    if not is_mobile_profile():
        return None
    try:
        return importlib.import_module("java").jclass(TAKER)
    except Exception:  # noqa: BLE001 - an app from before, or no app at all
        return None


def is_here() -> bool:
    """Whether KT runs in an app that shows notifications; blocks the first time."""
    return _taker() is not None


def hand_over(text: bytes) -> bool:
    """Give the app a message; False when nobody takes it. Blocks."""
    if (taker := _taker()) is None:
        return False
    taker.take(text.decode())
    return True


__all__ = ["SCHEME", "hand_over", "is_here"]
