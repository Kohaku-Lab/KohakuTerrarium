"""A device that needs no push service: the app this KT runs in shows its notifications."""

from kohakuterrarium.utils.platform.phone_app import app_class

# How such a device is addressed.
SCHEME = "app:"
# The class of the app that takes a message, as a push service would bring it.
TAKER = "Notices"


def is_here() -> bool:
    """Whether KT runs in an app that shows notifications; blocks the first time."""
    return app_class(TAKER) is not None


def hand_over(text: bytes) -> bool:
    """Give the app a message; False when nobody takes it. Blocks."""
    if (taker := app_class(TAKER)) is None:
        return False
    taker.take(text.decode())
    return True


__all__ = ["SCHEME", "hand_over", "is_here"]
